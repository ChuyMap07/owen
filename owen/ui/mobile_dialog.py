"""Buzón privado opcional. El hilo de red nunca recibe referencias al mapa ni al agente."""
import queue

from qgis.PyQt.QtCore import QTimer, Qt
from qgis.PyQt.QtWidgets import (QCheckBox, QDialog, QLabel, QLineEdit, QListWidget, QMessageBox, QPushButton,
                                 QVBoxLayout, QWidget)
from ..core import mobile, phone_link, settings, telegram_bot
from ..core.i18n import tr
from ..tools import mobile_map
from ..tools.registry import ToolError
from . import data_icons, icons, theme
from .widgets import DialogHead
from .data_hub import _row, _text, mark

HELP = ("Usa /estado, /capas, /seleccion o /distancia lat1 lon1 lat2 lon2. Escribe una orden para revisión "
        "en QGIS. /cancelar vacía la bandeja y /desconectar cierra la sesión.")
WA_HELP = ("Consultas · /estado, /capas, /seleccion, /utm lat lon, /distancia lat1 lon1 lat2 lon2. "
           "Con aprobación en QGIS · /punto lat lon, /sitios, /fuentes, /complementos, /comparar. "
           "Usa grados WGS84. /cancelar vacía la bandeja y /desconectar cierra la sesión.")
WA_LOCATION = "También puedes compartir una ubicación fija para revisarla como punto en QGIS."
REMOTE_HELP = ("Control remoto por una hora. Escribe directamente a Owen. Prueba «Lista las capas». "
               "Confirma cambios con /aprobar y el código recibido. /cancelar detiene la petición "
               "y vacía la bandeja. /desconectar cierra la sesión. Usa /estado, /capas o /seleccion.")
FULL_HELP = ("Escríbeme como en el chat de QGIS, o manda una nota de voz. Te enseño el plan y espero tu «Aceptar» "
             "antes de cambiar algo.\n\nEjemplos\n"
             "• Descarga la carta F14B24 y carga las curvas de nivel\n"
             "• Haz un mapa de los municipios de Colima\n"
             "• Mándame el mapa\n"
             "• Mándame el layout en PDF\n"
             "• Mándame la capa Municipios en KML")
FIELD_HELP = "En campo, comparte tu ubicación para guardar un punto y después manda una foto con su comentario."
MENU = (("mapa", "Ver el mapa de QGIS"), ("capas", "Cuántas capas hay"), ("proyectos", "Abrir un proyecto reciente"),
        ("archivos", "Recibir los últimos archivos"), ("deshacer", "Deshacer lo último que hizo Owen"),
        ("estado", "Qué está haciendo Owen"), ("cancelar", "Detener lo que está haciendo"),
        ("ayuda", "Qué puedo pedir"), ("desconectar", "Dejar de controlar QGIS desde aquí"))
FIELD_MINUTES = 15          # una foto y una ubicación mandadas en este lapso son del mismo punto
ERRORS = {"invalid": "Telegram rechazó el token. Revísalo en BotFather.",
          "conflict": "Otro servicio utiliza este bot. Crea uno exclusivo para Owen.",
          "network": "Se perdió la conexión. Comprueba Internet y vuelve a vincular."}
WA_ERRORS = {"invalid": "Comprueba la dirección, la versión y la clave del puente de WhatsApp.",
             "conflict": "Hay otra sesión o esta caducó. Espera 45 segundos y vuelve a vincular.",
             "network": "No se pudo comunicar con el puente o con Meta. Revisa el servicio y vuelve a vincular."}


def distance(text):
    from qgis.core import QgsCoordinateReferenceSystem, QgsDistanceArea, QgsPointXY, QgsProject
    try:
        a, b, c, d = map(float, text.split()[1:])
        if not (-90 <= a <= 90 and -90 <= c <= 90 and -180 <= b <= 180 and -180 <= d <= 180):
            raise ValueError
        measure = QgsDistanceArea()
        measure.setSourceCrs(QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance().transformContext())
        if not measure.setEllipsoid("WGS84"):
            raise ValueError
        meters = measure.measureLine(QgsPointXY(b, a), QgsPointXY(d, c))
        return tr("Distancia geodésica WGS84 · %.2f m") % meters
    except (ValueError, RuntimeError, OverflowError):
        return tr("Usa grados decimales. Ejemplo /distancia 19 -99 20 -99")


def _open_url(url):
    from qgis.PyQt.QtCore import QUrl
    from qgis.PyQt.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl(url))


def recent_projects():
    """[(clave, nombre, ruta)] de los proyectos recientes de QGIS que siguen en su carpeta."""
    import hashlib
    import os
    from qgis.core import QgsSettings
    found = QgsSettings()
    found.beginGroup("UI/recentProjects")
    out = []
    for group in sorted((g for g in found.childGroups() if g.isdigit()), key=int):
        path = str(found.value(group+"/path", "") or "")
        if os.path.isfile(path):
            name = os.path.splitext(os.path.basename(path))[0]
            out.append((hashlib.sha256(path.encode()).hexdigest()[:12], name, path))
    return out


class MobileDialog(QDialog):
    def __init__(self, dock, whatsapp=False):
        super().__init__(dock)
        self.wa = whatsapp
        self.dock, self.session, self.poller = dock, None, None
        self.bot = self.problem = ""
        self.setProperty("owenPrivate", True)
        self.setObjectName("OwenMobile")
        self.setWindowTitle(tr("Owen · WhatsApp" if self.wa else "Owen · Telegram"))
        self.resize(620, 465)
        self.setStyleSheet(theme.dialog_qss(theme.tokens(), self.objectName()) + """
            QListWidget { background: %(bg_field)s; color: %(text_primary)s; border: 1px solid %(border_subtle)s; }
            QListWidget::item {padding: 7px;}
            QListWidget::item:selected { background: %(accent_soft)s; color: %(accent_text)s; }
        """ % theme.tokens())
        v = QVBoxLayout(self)
        v.setContentsMargins(19, 16, 19, 18)
        v.setSpacing(10)
        t = theme.tokens()
        v.addWidget(DialogHead(t, data_icons.icon("whatsapp" if self.wa else "telegram"),
                               tr("Conectar WhatsApp" if self.wa else "Conectar Telegram"),
                               tr("Manda peticiones a Owen desde el teléfono.")))
        self.setup = QWidget()
        form = QVBoxLayout(self.setup)
        form.setContentsMargins(0, 0, 0, 0)
        if self.wa:
            form.addWidget(_text("1. Usa un puente de confianza conectado a WhatsApp Business de Meta. "
                                 "La cuenta personal envía órdenes al número de la empresa."))
            self.address = QLineEdit()
            self.address.setPlaceholderText("https://owen.example.org")
            form.addWidget(self.address)
            form.addWidget(_text("2. Introduce la clave del puente de Owen. Conserva las claves de Meta en el servidor."))
        else:
            form.addWidget(_text("1. En Telegram abre @BotFather y usa /newbot. Crea un bot exclusivo para Owen."))
            father = QPushButton(tr("Abrir BotFather en este equipo"))
            father.clicked.connect(lambda: _open_url("https://t.me/BotFather"))
            theme.outline(father, icons.send_icon, t)
            line = _row(father)
            line.addStretch(1)
            form.addLayout(line)
            form.addWidget(_text("2. Pega aquí el token de ese bot. Sólo se usa en memoria durante la sesión."))
        self.token = QLineEdit()
        self.token.setEchoMode(getattr(QLineEdit, "EchoMode", QLineEdit).Password)
        self.token.setPlaceholderText(tr("Clave del puente" if self.wa else "Token de BotFather"))
        self.connect_btn = theme.set_class(QPushButton(tr("Conectar")), "primary")
        self.connect_btn.clicked.connect(self.connect_bot)
        form.addLayout(_row(self.token, self.connect_btn))
        v.addWidget(self.setup)
        self.status = _text("")
        self.status.setTextInteractionFlags(getattr(Qt, "TextInteractionFlag", Qt).TextSelectableByMouse)
        v.addWidget(self.status)
        self.qr = QLabel()
        self.qr.setAlignment(getattr(Qt, "AlignmentFlag", Qt).AlignCenter)
        self.qr.hide()
        v.addWidget(self.qr)
        self.counts = QCheckBox(tr("Permitir recuentos de capas y selección sin nombres ni atributos"))
        v.addWidget(self.counts)
        self.folder = None
        if not self.wa:
            from .mobile_preview import MapPreview
            self.preview = MapPreview(self)
            self.remote = QCheckBox(tr("Control remoto durante una hora · enviar mensajes al chat de Owen"))
            self.remote.toggled.connect(self.refresh)
            v.addWidget(self.remote)
            self.permissions = QWidget()
            options = QVBoxLayout(self.permissions)
            options.setContentsMargins(0, 0, 0, 0)
            options.addWidget(_text("Comparte nombres de capas, recuentos y estadísticas con Telegram. "
                                    "Confirma los cambios en el teléfono. Usa un proyecto sin datos sensibles."))
            self.answers = QCheckBox(tr("También enviar respuestas libres del modelo, que pueden incluir datos del proyecto"))
            options.addWidget(self.answers)
            self.maps = QCheckBox(tr("Permitir /mapa · enviar la vista con capas y etiquetas visibles a Telegram"))
            options.addWidget(self.maps)
            self.choose = QPushButton()
            self.choose.clicked.connect(self.choose_folder)
            options.addWidget(self.choose)
            self.full = QCheckBox(tr("Control completo · pedir desde el teléfono lo mismo que en este chat"))
            self.full.setToolTip(tr("Los cambios esperan tu «Aceptar» en el teléfono. Código, SQL, instalaciones y "
                                    "borrados sólo se hacen frente a QGIS."))
            self.full.toggled.connect(self.full_toggled)
            options.addWidget(self.full)
            self.extra = QWidget()
            more = QVBoxLayout(self.extra)
            more.setContentsMargins(18, 0, 0, 0)
            self.files = QCheckBox(tr("Mandar al teléfono los mapas y archivos que haga Owen"))
            self.field = QCheckBox(tr("Guardar como puntos las ubicaciones y fotos que mande"))
            self.keep = QCheckBox(tr("Recordar este teléfono y conectarlo solo al abrir QGIS"))
            self.keep.setToolTip(tr("El token se guarda cifrado para tu usuario de Windows. En otros sistemas, en un "
                                    "archivo que sólo tú puedes leer. Desconectar lo borra."))
            self.awake = QCheckBox(tr("No dejar que el equipo se suspenda mientras esté conectado"))
            self.keep.toggled.connect(self.refresh)
            for box in (self.files, self.field, self.keep, self.awake):
                more.addWidget(box)
            options.addWidget(self.extra)
            v.addWidget(self.permissions)
            self.awake_guard = phone_link.Awake()
            self._reset_field()
        self.approve = theme.set_class(QPushButton(tr("Autorizar este chat privado")), "primary")
        self.approve.clicked.connect(self.pair)
        v.addWidget(self.approve)
        self.notice = _text("Meta y el puente reciben los mensajes. Evita datos sensibles. "
                          "Usa /ayuda para ver las órdenes disponibles. Los cambios se aprueban aquí." if self.wa else
                          "Telegram recibe los mensajes. Evita datos sensibles. Sólo se envían respuestas breves "
                          "a tu chat vinculado. Las órdenes libres requieren revisión aquí.")
        self.notice.setStyleSheet(theme.muted(t))
        v.addWidget(self.notice)
        self.inbox = QListWidget()
        self.inbox.setWordWrap(True)
        self.inbox.setTextElideMode(getattr(Qt, "TextElideMode", Qt).ElideNone)
        self.inbox.currentRowChanged.connect(self.selection)
        v.addWidget(self.inbox, 1)
        self.detail = _text("")
        v.addWidget(self.detail)
        self.forward = theme.set_class(QPushButton(tr("Revisar en QGIS" if self.wa else
                                                      "Enviar a Owen para procesar")), "primary")
        self.drop = QPushButton(tr("Descartar orden"))
        self.forward.clicked.connect(lambda: self.take(True))
        self.drop.clicked.connect(lambda: self.take(False))
        v.addLayout(_row(self.drop, self.forward))
        if self.wa:
            self.batch = QPushButton()
            self.batch.clicked.connect(lambda: self.take(True, batch=True))
            v.addWidget(self.batch)
        self.background = QPushButton(tr("Mantener conectado en segundo plano"))
        self.background.clicked.connect(self.hide)
        self.end = QPushButton(tr("Desconectar"))
        self.end.clicked.connect(self.forget)
        v.addLayout(_row(self.background, self.end))
        v.addStretch(0)
        for btn in self.findChildren(QPushButton):
            btn.setAutoDefault(False)
        self.timer = QTimer(self)
        self.timer.setInterval(300)
        self.timer.timeout.connect(self.tick)
        dock.tools.project.fileNameChanged.connect(self.project_event)
        dock.tools.project.cleared.connect(self.project_event)
        self.refresh()

    def reject(self):
        if not (self.session and self.session.keep):     # el teléfono recordado sigue aunque se cierre la ventana
            self.disconnect_bot()
        super().reject()

    def _reset_field(self):
        self.last_files, self.spot, self.photo = [], None, None
        self.modal_since = self.typed = self.told_late = 0
        self.modal = None

    def full_toggled(self, on):
        for box in (self.maps, self.files, self.field, self.keep, self.awake):
            box.setChecked(on)
        self.refresh()

    def project_event(self, *_):
        if not self.project_changed():
            self.disconnect_bot()

    def project_changed(self):
        """El teléfono recordado no depende del proyecto. Lo pendiente era para el anterior y se descarta."""
        s = self.session
        if self.wa or not s or not s.keep or not s.owner:
            return False
        if self.dock._exec is None:
            if self.turn():
                self.turn().cancel()
            s.orders.clear()
        self.spot = self.photo = None
        return True

    def resume(self, record):
        if self.session:
            return
        self.session = mobile.Session.restore(record)
        self.poller = telegram_bot.Poller(record["token"], persistent=True)
        self.restored = True
        self.awake_guard.set(bool(record.get("awake")))
        self.begin()

    def begin(self):
        if not self.wa:
            self.poller.protect = not self.session.full
        self.destroyed.connect(self.poller.stop.set)
        self.problem = ""
        self.timer.start()
        self.refresh()

    def forget(self, *_):
        """Desconectar a propósito también olvida el teléfono."""
        if not self.wa:
            phone_link.forget(settings.data_dir())
        self.disconnect_bot()

    def choose_folder(self):
        import os
        from qgis.PyQt.QtWidgets import QFileDialog
        s = self.session
        if self.folder:
            self.folder = None
        elif s and s.candidate:
            chosen = QFileDialog.getExistingDirectory(self, tr("Carpeta local para exportaciones nuevas"))
            if chosen and self.session is s and s.candidate:
                path = os.path.realpath(chosen)
                if os.path.isdir(path) and not path.startswith(("//", "\\\\")):
                    self.folder = path
        self.refresh()

    def turn(self):
        turn = getattr(self.dock, "_remote_turn", None)
        return turn if turn and turn.session is self.session else None

    def connect_bot(self):
        if self.session:
            return
        token = self.token.text().strip()
        self.token.clear()
        if self.wa:
            from ..core import whatsapp
            address = self.address.text().strip()
            self.address.clear()
            if not whatsapp.valid(address, token):
                self.status.setText(tr(WA_ERRORS["invalid"]))
                return
        elif not telegram_bot.valid_token(token):
            self.status.setText(tr("Revisa el formato del token."))
            return
        self.session = mobile.Session(whatsapp=self.wa)
        self.poller = whatsapp.Poller(address, token) if self.wa else telegram_bot.Poller(token)
        self._token = None if self.wa else token     # sólo hasta autorizar, por si se pide recordar el teléfono
        self.restored = False
        self.begin()

    def disconnect_bot(self, *_):
        self.timer.stop()
        if not self.wa:
            self.preview.cancel()
            self.full.setChecked(False)
            self.maps.setChecked(False)
            self.awake_guard.set(False)
            self._reset_field()
        self._token = None
        turn = self.turn()
        if self.poller:
            self.poller.stop.set()
            try:
                self.destroyed.disconnect(self.poller.stop.set)
            except (TypeError, RuntimeError):
                pass
        if self.session:
            self.session.close()
        self.session = self.poller = None
        if turn:
            turn.cancel()
        self.folder = None
        if not self.wa:
            self.remote.setChecked(False)
            self.answers.setChecked(False)
        self.token.clear()
        if self.wa:
            self.address.clear()
        self.counts.setChecked(False)
        self.bot = self.problem = ""
        self.inbox.clear()
        self.refresh()

    def reply(self, text, keyboard=None):
        if self.session and self.session.owner:
            owner = self.session.owner
            sent = self.poller.send(owner, text, keyboard) if keyboard else self.poller.send(owner, text)
            if not sent:
                self.problem = tr("Hay demasiadas respuestas pendientes. Espera unos segundos.")

    def pair(self):
        direct = not self.wa and self.remote.isChecked()
        full = direct and self.full.isChecked()
        s = self.session
        if s and s.approve(self.counts.isChecked(), remote=direct, share_map=direct and self.maps.isChecked(),
                           share_answers=direct and self.answers.isChecked(), folder=self.folder, full=full,
                           keep=full and self.keep.isChecked(), field=full and self.field.isChecked(),
                           share_files=full and self.files.isChecked()):
            if full:
                self.poller.protect = False      # son sus propios mapas: que los pueda guardar y reenviar
                self.poller.persistent = True    # un corte de Internet no obliga a volver al escritorio
                self.poller.menu(s.owner, [(c, tr(d)) for c, d in MENU])
                self.awake_guard.set(self.awake.isChecked())
            if s.keep:
                options = {k: getattr(s, k) for k in phone_link.FLAGS if k != "awake"}
                try:
                    phone_link.save(settings.data_dir(), self._token, s.owner,
                                    dict(options, awake=self.awake.isChecked()), s.folder)
                except (OSError, AttributeError):
                    self.problem = tr("No pude guardar la conexión. Seguirá activa hasta que cierres QGIS.")
            self._token = None
            self.reply(tr("Owen vinculado.")+" "+self.guide())
            self.refresh()

    def guide(self):
        if self.session and self.session.full:
            return tr(FULL_HELP)+("\n\n"+tr(FIELD_HELP) if self.session.field else "")
        if self.session and self.session.remote_until:
            return tr(REMOTE_HELP)+(" "+tr("Usa /mapa para recibir una imagen.") if self.session.share_map else "")
        return tr(WA_HELP)+" "+tr(WA_LOCATION) if self.wa else tr(HELP)

    def handle(self, update):
        s = self.session
        event = s.receive(update)
        if event == "stop":
            self.forget()
            return
        if not event:
            return
        if s.full and self.handle_full(event, update):
            self.refresh()
            return
        if event == "clear" and not self.wa:
            self.preview.cancel()
        if event == "map":
            self.preview.request()
        elif event == "no_map":
            self.reply(tr("Compartir el mapa está desactivado en QGIS."))
        elif event in ("approve", "button"):
            from .remote_turn import BAD_CODE
            turn = self.turn()
            if turn and event == "button":
                turn.button(update["callback_query"]["data"])
            elif turn:
                turn.approve(update["message"]["text"])
            else:
                self.reply(tr(BAD_CODE))
        elif event == "clear" and self.turn():
            self.turn().cancel()
        elif event == "queued" and s.remote_until:
            from .remote_turn import FAIL, RemoteTurn, occupied
            if occupied(self.dock):
                self.reply(tr("Owen está ocupado o fuera del modo Acciones. La orden queda para revisión en QGIS."))
            else:
                order = s.orders.pop()
                turn = RemoteTurn(self)
                try:
                    self.dock._send_text(order.text, remote=turn)
                    if self.turn() is None:
                        self.reply(tr(FAIL))
                except Exception:
                    if self.turn():
                        turn.cancel()
                    else:
                        self.reply(tr(FAIL))
        elif event == "status":
            state = tr("Ocupado") if self.dock.busy else tr("Disponible")
            if self.turn() and self.dock._exec is not None:
                ex = self.dock._exec
                state += " · "+tr("Pasos ejecutados · %d/%d") % (len(ex["results"]), len(ex["steps"]))
            self.reply(tr("Owen · %s. Órdenes pendientes · %d") % (state, len(s.orders)))
        elif event == "capas":
            self.reply(tr("Capas del proyecto · %d") % len(self.dock.tools.project.mapLayers()))
        elif event == "seleccion":
            from qgis.core import QgsVectorLayer
            layer = self.dock.iface.activeLayer()
            self.reply(tr("Elementos seleccionados en la capa activa · %d") % layer.selectedFeatureCount()
                       if isinstance(layer, QgsVectorLayer) else tr("No hay una capa vectorial activa."))
        elif event == "distance":
            self.reply(distance((update["text"] if self.wa else update["message"]["text"]).strip()))
        elif event == "utm":
            self.reply(mobile_map.utm((update["text"] if self.wa else update["message"]["text"]).strip()))
        elif event == "help":
            self.reply(self.guide())
        elif event != "pair":
            answers = {"queued": "Orden recibida. Revísala en QGIS durante los próximos 15 minutos.",
                       "private": "Los recuentos están desactivados en QGIS.",
                       "clear": "Se vació la bandeja de órdenes pendientes.",
                       "full": "Bandeja llena. Revisa las órdenes en QGIS.",
                       "point_error": "Usa /punto lat lon en grados WGS84. Ejemplo /punto 26.08 -98.29",
                       "invalid": "Envía una orden sin credenciales."}
            self.reply(tr(answers[event]))
        self.refresh()

    # ------------------------------------------------------------------ control completo
    def handle_full(self, event, update):
        """Lo que sólo existe con control completo. True si ya quedó atendido."""
        message = update.get("message") or {}
        turn = self.turn()
        if event == "late":
            return True                 # el aviso va en tick(), uno solo aunque lleguen varios mensajes
        if event == "button":
            data = update["callback_query"]["data"]
            if data.startswith("ow:go:"):
                self.go(data[6:])
                return True
            if data.startswith("ow:pr:"):
                self.open_project(data[6:])
                return True
        elif event == "media":
            self.media(mobile.media(message), message)
            return True
        elif event == "field":
            self.field_text(message["text"].strip())
            return True
        elif event in ("deshacer", "proyectos", "archivos"):
            self.go({"deshacer": "undo", "proyectos": "projects", "archivos": "files"}[event])
            return True
        elif event == "clear" and not turn and self.dock._pending is not None:
            self.dock._reject_plan()    # un plan que quedó esperando frente a QGIS
        elif event == "queued":
            if turn and turn.answer(self.session.orders[-1].text):
                self.session.orders.pop()
                return True
            self.next_order()
            return True
        return False

    def next_order(self):
        """Atiende la orden más antigua si Owen está libre. Si no, se queda en la fila y corre al terminar."""
        from .remote_turn import FAIL, RemoteTurn, occupied
        s, dock = self.session, self.dock
        turn = self.turn()
        if turn and turn.proposal and turn.proposal.code:
            turn.finish(tr("Descarté el plan anterior y sigo con tu nueva petición."))
        if not s.orders:
            return
        text = s.orders[0].text
        from ..core.remote_full import send_intent
        wanted = send_intent(text)
        if occupied(dock, full=True):
            if dock._pending is not None and not self.turn():
                self.reply(tr("En QGIS quedó un plan esperando respuesta. Manda /cancelar para descartarlo y seguir."))
            elif s.orders[-1].number not in getattr(self, "_told", ()):
                self._told = {o.number for o in s.orders}
                self.reply(tr("Estoy ocupado. Tu orden quedó en la fila (%d) y la hago al terminar.") % len(s.orders))
            return
        s.orders.popleft()
        if wanted and self.send_wanted(wanted):
            return
        from ..core import modes
        draft = dock.input.toPlainText()
        if dock.mode != modes.ACCIONES:
            dock.set_mode(modes.ACCIONES)
        turn = RemoteTurn(self)
        try:
            dock._send_text(text, remote=turn)
            if self.turn() is not turn:          # sin motor instalado, por ejemplo
                self.reply(tr(FAIL))
        except Exception:
            if self.turn():
                turn.cancel()
            else:
                self.reply(tr(FAIL))
        finally:
            if draft:
                dock.input.setPlainText(draft)

    def go(self, what):
        from ..tools.registry import ToolError
        if what == "map":
            self.show_map()
        elif what == "files":
            self.send_wanted(("files",))
        elif what == "undo":
            if self.dock.busy:
                self.reply(tr("Espera a que termine lo que estoy haciendo, o manda /cancelar."))
                return
            from ..core.remote_full import clean
            try:
                self.reply(clean(self.dock.tools.registry.execute("undo_last_change", {})["message"]),
                           [[{"text": tr("Ver el mapa"), "callback_data": "ow:go:map"}]])
            except (ToolError, RuntimeError) as exc:
                self.reply(clean(exc) or tr("No pude deshacerlo."))
        elif what == "close":
            self.close_modal()
        elif what == "projects":
            rows = [[{"text": name[:60], "callback_data": "ow:pr:"+key}] for key, name, _p in recent_projects()[:8]]
            self.reply(tr("¿Qué proyecto abro?") if rows else tr("No hay proyectos recientes en QGIS."), rows or None)

    def show_map(self):
        if self.session.share_map:
            title = self.dock.tools.project.title() or self.dock.tools.project.baseName()
            self.preview.request(title)
        else:
            self.reply(tr("Compartir el mapa está desactivado en QGIS."))

    def open_project(self, key):
        path = next((p for k, _n, p in recent_projects() if k == key), None)
        project = self.dock.tools.project
        if self.dock.busy:
            self.reply(tr("Espera a que termine lo que estoy haciendo, o manda /cancelar."))
        elif not path:
            self.reply(tr("Ese proyecto ya no está en su carpeta."))
        elif project.isDirty() and project.mapLayers():
            self.reply(tr("El proyecto abierto tiene cambios sin guardar. Escribe «guarda el proyecto» y vuelve a elegir."))
        else:
            self.modal_since = 0
            self.watch_until = self.session.clock()+120

            def run():
                self.dock.iface.addProject(path)
                self.reply(tr("Abrí el proyecto. Capas · %d") % len(project.mapLayers()),
                           [[{"text": tr("Ver el mapa"), "callback_data": "ow:go:map"}]])
            QTimer.singleShot(0, run)

    def after_buttons(self, results):
        """Botones para seguir después de una respuesta, según lo que se hizo."""
        row = []
        if any(r["ok"] for r in results):
            if self.session and self.session.share_map:
                row.append({"text": tr("Ver el mapa"), "callback_data": "ow:go:map"})
            names = [r["tool"] for r in results if r["ok"]]
            registry = self.dock.tools.registry
            if any(n in registry.names() and registry.risk_of(n) == "edit" for n in names) and self.dock.tools._undo:
                row.append({"text": tr("Deshacer"), "callback_data": "ow:go:undo"})
        return [row] if row else None

    def deliver(self, results, layouts):
        """Al terminar un turno: manda los documentos nuevos y una imagen del layout que se hizo o cambió."""
        from ..core.remote_full import files_of
        auto, rest = files_of(results)
        if auto or rest:
            self.last_files = auto+rest
        if not self.session or not self.session.share_files:
            return
        self.send_files(auto[:5])
        if any(p.lower().endswith((".pdf", ".png", ".jpg", ".jpeg", ".svg")) for p in auto):
            return
        manager = self.dock.tools.project.layoutManager()
        names = [r["result"]["layout"] for r in results if r["ok"] and isinstance(r.get("result"), dict)
                 and isinstance(r["result"].get("layout"), str) and self.risky(r["tool"])]
        names += [l.name() for l in manager.printLayouts() if l.name() not in layouts]
        layout = manager.layoutByName(names[-1]) if names else None
        if layout is not None:
            from ..tools.phone_tools import layout_jpeg
            try:
                self.poller.send_map(self.session.owner, layout_jpeg(layout), layout.name())
            except (ValueError, RuntimeError, AttributeError):
                pass

    def risky(self, tool):
        registry = self.dock.tools.registry
        return tool in registry.names() and registry.risk_of(tool) == "edit"

    def send_files(self, paths):
        import os
        big = []
        for path in paths:
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            if 0 < size <= telegram_bot.MAX_UPLOAD:
                self.poller.send_file(self.session.owner, path)
            else:
                big.append(os.path.basename(path))
        if big:
            self.reply(tr("Quedó en tu equipo, pero pesa más de lo que admite Telegram: %s") % ", ".join(big))

    def send_wanted(self, wanted):
        """«Mándame el mapa», «el layout», «la capa…» o «los archivos». False si Owen debe contestar como siempre."""
        from ..core.remote_full import clean
        from ..tools import phone_tools
        kind = wanted[0]
        if kind == "map":
            self.show_map()
            return True
        if not self.session.share_files:
            self.reply(tr("Mandar archivos está desactivado en QGIS."))
            return True
        if kind == "files":
            if self.last_files:
                self.send_files(self.last_files[:8])
            else:
                self.reply(tr("Todavía no he hecho archivos en esta sesión."))
            return True
        try:
            self.send_files([phone_tools.export(self.dock.tools, *wanted)])
        except (ToolError, RuntimeError, KeyError) as exc:
            self.reply(clean(exc))
        return True

    # ---------------------------------------------------------- lo que manda el teléfono
    def media(self, item, message):
        s = self.session
        if item["kind"] == "voice":
            from ..core import voice
            size = settings.voice_value("size", "base")
            if not voice.dictation_ready() or not voice.model_downloaded(size):
                self.reply(tr("Para entenderte por voz, activa el dictado en QGIS: Configuración › Voz. "
                              "Mientras, escríbeme."))
            elif item["big"] or item["seconds"] > 120:
                self.reply(tr("Manda notas de voz de hasta dos minutos."))
            else:
                self.poller.fetch(s.owner, item["file"], {"kind": "voice", "size": size})
            return
        if not s.field:
            self.reply(tr("Guardar ubicaciones y fotos está desactivado en QGIS."))
        elif item["kind"] == "location":
            self.save_spot(item["lat"], item["lon"], accuracy=item["accuracy"])
        elif item["big"]:
            self.reply(tr("La foto pesa más de 20 MB. Mándala como foto, no como archivo."))
        else:
            self.poller.fetch(s.owner, item["file"], {"kind": "photo", "note": item["note"], "suffix": item["suffix"]})

    def recent(self, thing):
        return thing if thing and self.session.clock()-thing["time"] < 60*FIELD_MINUTES else None

    def save_spot(self, lat, lon, note="", accuracy=None):
        from ..tools import phone_tools
        photo = self.recent(self.photo) or {}
        try:
            fid, total = phone_tools.add_point(self.dock.tools, lat, lon, note or photo.get("note", ""),
                                               photo.get("path", ""), accuracy)
        except (ToolError, RuntimeError, OSError):
            self.reply(tr("No pude guardar el punto. Revisa QGIS."))
            return
        self.photo = None
        self.spot = {"fid": fid, "lat": lat, "lon": lon, "photo": photo.get("path"), "time": self.session.clock()}
        self.reply(tr("Punto guardado en «Puntos del teléfono» (%d en total).") % total+" "+(
            tr("Le puse la foto que mandaste.") if photo else
            tr("Manda una foto con comentario, o escribe /nota y el texto, para completarlo.")))

    def field_text(self, text):
        verb, _, rest = text.partition(" ")
        rest = rest.strip()
        if verb.lower() == "/punto":
            parts = rest.replace(",", " ").split(None, 2)
            try:
                lat, lon = mobile.coordinates("/punto "+" ".join(parts[:2]))
            except ValueError:
                self.reply(tr("Usa /punto lat lon en grados WGS84. Ejemplo /punto 26.08 -98.29"))
                return
            self.save_spot(lat, lon, parts[2] if len(parts) > 2 else "")
            return
        spot = self.recent(self.spot)
        if not spot:
            self.reply(tr("Primero comparte una ubicación."))
            return
        self.complete_spot(spot, nota=rest)

    def complete_spot(self, spot, **values):
        from ..tools import phone_tools
        try:
            if values.get("foto") and spot["photo"]:    # segunda foto del mismo lugar: otro punto igual
                spot["fid"], _n = phone_tools.add_point(self.dock.tools, spot["lat"], spot["lon"])
            phone_tools.update_point(self.dock.tools, spot["fid"], **values)
        except (ToolError, RuntimeError, OSError):
            self.reply(tr("No pude guardar el punto. Revisa QGIS."))
            return
        spot["photo"] = values.get("foto") or spot["photo"]
        self.reply(tr("Listo, lo agregué al último punto."))

    def received(self, tag, data):
        """Un archivo del dueño ya bajado por el hilo de red."""
        if not data:
            self.reply(tr("No pude recibir el archivo. Vuelve a mandarlo."))
            return
        if tag["kind"] == "voice":
            from .workers import FuncWorker
            from ..core import voice
            worker = FuncWorker(lambda: voice.transcribe_bytes(data, tag["size"]), self)
            session = self.session
            worker.done.connect(lambda text: self.heard(session, text))
            worker.failed.connect(lambda _e: self.heard(session, ""))
            worker.finished.connect(worker.deleteLater)
            worker.start()
            return
        from ..tools import phone_tools
        try:
            path = phone_tools.save_photo(data, tag["suffix"])
            place = phone_tools.photo_place(path)
        except (ToolError, RuntimeError, OSError):
            self.reply(tr("No pude guardar la foto."))
            return
        spot = self.recent(self.spot)
        if place:
            self.photo = {"path": path, "note": tag["note"], "time": self.session.clock()}
            self.save_spot(*place)
        elif spot:
            self.complete_spot(spot, foto=path, nota=tag["note"])
        else:
            self.photo = {"path": path, "note": tag["note"], "time": self.session.clock()}
            self.reply(tr("Guardé la foto. Comparte tu ubicación en los próximos %d minutos para ponerla en el mapa.")
                       % FIELD_MINUTES)

    def heard(self, session, text):
        if session is not self.session or session.closed:
            return
        text = " ".join(str(text or "").split())[:800]
        if not text:
            self.reply(tr("No entendí la nota de voz. Intenta de nuevo o escríbeme."))
            return
        self.reply(tr("Entendí: «%s»") % text)
        event = session.push(text)
        if event == "queued":
            turn = self.turn()
            if turn and turn.answer(text):
                session.orders.pop()
            elif session.full:
                self.next_order()
        self.refresh()

    # ---------------------------------------------------------- vigilancia
    def watch(self):
        """Cada tick con control completo: fila, avisos de escritura y ventanas que bloquean QGIS."""
        from qgis.PyQt.QtWidgets import QApplication
        s = self.session
        now = s.clock()
        if s.late and now-self.told_late > 3:
            n, s.late, self.told_late = s.late, 0, now
            self.reply(tr("Llegaron %d mensajes mientras QGIS estaba cerrado o el equipo suspendido. No los hice: "
                          "vuelve a mandar lo que todavía quieras.") % n)
        turn = self.turn()
        waiting = turn and turn.proposal and turn.proposal.code
        if turn and not waiting and now-self.typed > 5:
            self.typed = now
            self.poller.typing(s.owner)
        modal = QApplication.activeModalWidget()
        if modal is None or modal is self or not (turn or now < getattr(self, "watch_until", 0)):
            self.modal, self.modal_since = None, 0
        elif not self.modal_since:
            self.modal_since = now
        elif self.modal is not modal and now-self.modal_since >= 3:
            from ..core.remote_full import clean
            self.modal = modal
            text = getattr(modal, "text", None)
            detail = text() if callable(text) else ""
            self.reply(tr("QGIS abrió una ventana y espera respuesta: %s") % clean(
                " · ".join(t for t in (modal.windowTitle(), detail if isinstance(detail, str) else "") if t), 400),
                [[{"text": tr("Cerrar esa ventana"), "callback_data": "ow:go:close"}]])
        if s.orders and not self.dock.busy and modal is None:
            self.next_order()

    def close_modal(self):
        from qgis.PyQt.QtWidgets import QApplication
        modal = QApplication.activeModalWidget()
        if modal is None or modal is self:
            self.reply(tr("Ya no hay ninguna ventana abierta."))
        else:
            modal.reject() if isinstance(modal, QDialog) else modal.close()
            self.reply(tr("Cerré la ventana."))

    def tick(self):
        if not self.session:
            return
        self.session.expire()
        if self.session.closed:
            self.disconnect_bot()
            self.status.setText(tr("Vinculación caducada. Vuelve a conectar."))
            return
        if self.turn():
            self.turn().tick()
        if self.session.full and self.session.owner and self.poller:
            self.watch()
        if self.inbox.count() != len(self.session.orders):
            self.refresh()
        for _ in range(20):
            if self.poller is None:
                return
            try:
                event, data = self.poller.events.get_nowait()
            except queue.Empty:
                return
            if event == "error":
                if data == "invalid" and not self.wa:      # token revocado: no insistir al abrir QGIS
                    phone_link.forget(settings.data_dir())
                self.disconnect_bot()
                self.status.setText(tr((WA_ERRORS if self.wa else ERRORS)[data]))
                return
            if event == "message":
                self.handle(data)
                continue
            if event == "file":
                if self.session and self.session.owner:
                    self.received(*data)
                continue
            if event == "lost":
                self.problem = tr("Un mensaje no llegó al teléfono.")
                self.refresh()
                continue
            if event == "ready":
                self.bot = data
                if self.restored:
                    self.poller.menu(self.session.owner, [(c, tr(d)) for c, d in MENU])
                    self.reply(tr("QGIS está abierto y te escucho. Manda /proyectos para abrir uno, o escríbeme."))
            self.problem = tr("Reconectando…") if event == "retry" else ""
            self.refresh()

    def refresh(self):
        s = self.session
        paired = bool(s and s.owner)
        self.setup.setVisible(not s)
        self.approve.setVisible(bool(s and s.candidate))
        direct = not self.wa and self.remote.isChecked()
        self.counts.setVisible(bool(s and s.candidate) and not direct)
        if not self.wa:
            full = direct and self.full.isChecked()
            self.remote.setText(tr("Control remoto · enviar mensajes al chat de Owen") if full and self.keep.isChecked()
                                else tr("Control remoto durante una hora · enviar mensajes al chat de Owen"))
            self.extra.setVisible(full)
            self.answers.setVisible(not full)
            self.choose.setVisible(not full)
            self.show_qr(s)
            self.remote.setVisible(bool(s and s.candidate))
            self.permissions.setVisible(bool(s and s.candidate and direct))
            self.choose.setText(tr("Desactivar exportaciones") if self.folder else
                                tr("Permitir exportaciones en una carpeta…"))
            self.choose.setToolTip(self.folder or "")
            self.notice.setVisible(not direct or paired)
            self.notice.setText(self.guide() if direct else tr(
                "Telegram recibe los mensajes. Evita datos sensibles. Sólo se envían respuestas breves "
                "a tu chat vinculado. Las órdenes libres requieren revisión aquí."))
        self.end.setVisible(bool(s))
        self.background.setVisible(paired)
        for w in (self.inbox, self.forward, self.drop, self.detail):
            w.setVisible(paired)
        if self.wa:
            if not s:
                status = tr("Sin conexión. Cerrar esta ventana desconecta WhatsApp.")
            elif not self.bot:
                status = tr("Comprobando el puente…")
            elif paired:
                status = tr("WhatsApp conectado · remitente terminado en %s") % self.bot
            elif s.candidate:
                status = tr("Remitente terminado en %s. Acepta sólo si acabas de enviar el código.") % self.bot
            else:
                status = tr("3. Desde la cuenta terminada en %s envía este mensaje al número de la empresa "
                            "antes de 5 minutos.") % self.bot + "\n/vincular " + s.code
        elif not s:
            status = tr("Sin conexión. Cerrar esta ventana desconecta el bot.")
        elif not self.bot:
            status = tr("Comprobando el bot…")
        elif paired:
            status = tr("Conectado a @%s · chat %d") % (self.bot, s.owner)
            if s.remote_until:
                status += " · "+tr("Control completo" if s.full else "Control remoto activo")
        elif s.candidate:
            status = tr("Solicitud del chat %d. Autoriza sólo si acabas de enviar el código.") % s.candidate
        else:
            status = tr("3. En el chat privado con @%s envía este mensaje antes de 5 minutos.") % self.bot
            status += "\n/vincular "+s.code
            status += "\n"+tr("O escanea este código con la cámara del teléfono y pulsa Iniciar.")
        self.status.setText(self.problem or status)
        selected = self.selected()
        self.inbox.clear()
        pos = 0
        if paired:
            for i, order in enumerate(s.orders):
                self.inbox.addItem(order.text)
                self.inbox.item(i).setData(getattr(Qt, "ItemDataRole", Qt).UserRole, order.number)
                if order.number == selected:
                    pos = i
            self.inbox.setCurrentRow(pos)
        self.selection()
        if self.wa:
            n = sum(o.text.startswith("/punto ") for o in s.orders) if paired else 0
            self.batch.setVisible(n >= 2)
            self.batch.setText(tr("Revisar %d puntos en una sola capa") % n)
            label = tr("WhatsApp · %d pendientes") % len(s.orders) if paired else tr("Conectar WhatsApp")
            self.dock.whatsapp_action.setText(label)
        else:
            label = tr("Telegram · %d pendientes") % len(s.orders) if paired else tr("Conectar Telegram")
            if paired and s.remote_until:
                label = tr("Control remoto activo")+" · "+label
            self.dock.mobile_action.setText(label)
        mark(self.dock.connect_btn, "whatsapp" if self.wa else "telegram", label if paired else "")

    def show_qr(self, s):
        """Código QR que abre el bot en el teléfono con el código de vinculación ya puesto."""
        text = "https://t.me/%s?start=%s" % (self.bot, s.code) if s and s.code and self.bot else ""
        self.qr.setVisible(bool(text))
        if text and self.qr.property("owenText") != text:
            from qgis.PyQt.QtGui import QImage, QPixmap
            from ..core import qr
            rows = qr.matrix(text)
            side = qr.SIZE+8
            image = QImage(side, side, getattr(QImage, "Format", QImage).Format_RGB32)
            image.fill(0xFFFFFFFF)
            for r, row in enumerate(rows):
                for c, dark in enumerate(row):
                    if dark:
                        image.setPixel(c+4, r+4, 0xFF000000)
            self.qr.setPixmap(QPixmap.fromImage(image.scaled(side*4, side*4)))
        self.qr.setProperty("owenText", text)

    def selected(self):
        item = self.inbox.currentItem()
        return item.data(getattr(Qt, "ItemDataRole", Qt).UserRole) if item else None

    def selection(self):
        selected = self.selected() is not None
        self.forward.setEnabled(selected)
        self.drop.setEnabled(selected)
        if selected:
            self.detail.setText(self.action_hint(self.inbox.currentItem().text()))
        else:
            self.detail.setText(tr(WA_LOCATION) if self.wa else tr("Sin órdenes pendientes. Prueba /ayuda desde Telegram."))

    def action_hint(self, text):
        if not self.wa:
            return tr("Revisa la orden completa. Se procesará en el chat actual de Owen.")
        if text.startswith("/punto "):
            return tr("Se creará una capa temporal con un punto WGS84 (latitud, longitud).")
        return tr("Se abrirá el panel solicitado. Tú eliges los datos en QGIS.")

    def confirm(self, order):
        prompt = self.action_hint(order.text) if self.wa else tr("¿Procesar esta orden en la conversación actual?")
        return self.confirm_text(prompt + "\n\n" + order.text)

    def confirm_text(self, text):
        dialog = QMessageBox(self)
        dialog.setWindowTitle(tr("Revisar orden de WhatsApp" if self.wa else "Revisar orden de Telegram"))
        dialog.setTextFormat(getattr(Qt, "TextFormat", Qt).PlainText)
        dialog.setText(text)
        buttons = getattr(QMessageBox, "StandardButton", QMessageBox)
        dialog.setStandardButtons(buttons.Yes | buttons.Cancel)
        dialog.setDefaultButton(buttons.Cancel)
        return dialog.exec() == buttons.Yes

    def take(self, process, batch=False):
        s = self.session
        if not s or not s.owner or (batch and (not self.wa or not process)):
            return
        number = self.selected()
        s.expire()
        if batch:
            orders = [o for o in s.orders if o.text.startswith("/punto ")]
        else:
            orders = [o for o in s.orders if o.number == number]
        if not orders or (batch and len(orders) < 2):
            self.refresh()
            return
        dock = self.dock
        def occupied():
            return (dock.busy or dock.attachments or dock.input.toPlainText() or dock._recorder is not None
                    or dock._checkpoint is not None)
        if process and occupied():
            self.detail.setText(tr("Termina el paso pendiente y deja libre la entrada del chat antes de continuar."))
            return
        if process:
            if batch:
                prompt = tr("¿Añadir estos %d puntos WGS84 a una capa temporal? Revisa la latitud y la longitud.") % len(orders)
                listing = "\n".join("%d. %s" % (i, o.text[7:]) for i, o in enumerate(orders, 1))
                ok = self.confirm_text(prompt+"\n\n"+listing)
            else:
                ok = self.confirm(orders[0])
            if not ok:
                return
            s.expire()
            if s is not self.session or any(o not in s.orders for o in orders) or occupied():
                self.refresh()
                return
        for order in orders:
            s.orders.remove(order)
        self.refresh()
        if process:
            self.hide()
            dock.show()
            dock.raise_()
            if self.wa:
                try:
                    if batch:
                        answer = mobile_map.add_points(dock.tools, [o.text for o in orders])
                    else:
                        answer = mobile_map.run(dock, orders[0].text)
                except (ToolError, RuntimeError, ValueError):
                    answer = tr("No se pudo completar la orden en QGIS.")
                if s is self.session:
                    self.reply(answer)
                return
            dock._send_text(orders[0].text)
            self.reply(tr("Orden enviada al chat de Owen. Revisa el resultado en QGIS."))
        else:
            self.reply(tr("Orden descartada en QGIS."))
