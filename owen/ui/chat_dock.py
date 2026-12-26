"""Panel de chat y orquestación del ciclo modelo → validación → confirmación → ejecución."""

import json
import re
import time

from qgis.core import Qgis, QgsMessageLog
from qgis.PyQt.QtCore import Qt, QTimer, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QDockWidget,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QSizePolicy,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..core import modes, persona, settings
from ..core.agent import ANSWER, ASK, AUTO, CONFIRM, ERROR, RETRY, Agent, Decision
from ..core.schema import RESPONSE_SCHEMA
from ..tools.registry import ToolError
from .workers import ModelWorker
from ..core.i18n import tr

LOG_TAG = "Owen"
_RISK_LABEL = {"read": "lectura", "view": "vista", "edit": "modifica", "code": "CÓDIGO"}


def _level(name):
    """Qgis.Info (QGIS 3) o Qgis.MessageLevel.Info (QGIS 4)."""
    group = getattr(Qgis, "MessageLevel", None)
    value = getattr(group, name, None) if group is not None else None
    return value if value is not None else getattr(Qgis, name)


def _version():
    """Versión de Owen (de metadata.txt), para saber de qué versión es cada fallo reportado."""
    import configparser
    import os
    try:
        cp = configparser.ConfigParser()
        cp.read(os.path.join(os.path.dirname(os.path.dirname(__file__)), "metadata.txt"), encoding="utf-8")
        return cp.get("general", "version", fallback="")
    except Exception:  # noqa: BLE001
        return ""



def _mentions_same_layers(text, steps, need_layers=False):
    """¿La frase anterior habla de las mismas capas que usaron los pasos que funcionaron? (aunque tenga una errata:
    «municipos» ≈ «Municipios»). Evita aprender «pinta ríos» → pasos sobre «Estados»."""
    from qgis.core import QgsProject
    from ..core.text import normalize, similarity
    words = [w for w in normalize(text).split() if len(w) > 2]
    names = []
    for st in steps:
        for key, value in (st.get("args") or {}).items():
            if key in ("layer", "input", "mask", "overlay", "layers") and value:
                for v in (value if isinstance(value, list) else [value]):
                    lyr = QgsProject.instance().mapLayer(str(v))
                    names.append(lyr.name() if lyr else str(v))
    if need_layers and not names:
        return False
    for name in names:
        parts = [w for w in normalize(name).split() if len(w) > 2]
        if parts and not any(similarity(w, p) >= 0.75 for w in words for p in parts):
            return False
    return True

def _log(msg, level=None):
    QgsMessageLog.logMessage(msg, LOG_TAG, _level(level or "Info"))


def _key(name):
    value = getattr(Qt, name, None)
    return value if value is not None else getattr(Qt.Key, name)


def _shift():
    value = getattr(Qt, "ShiftModifier", None)
    return value if value is not None else Qt.KeyboardModifier.ShiftModifier


def _ctrl():
    value = getattr(Qt, "ControlModifier", None)
    return value if value is not None else Qt.KeyboardModifier.ControlModifier


def _end():
    from qgis.PyQt.QtGui import QTextCursor
    value = getattr(QTextCursor, "End", None)
    return value if value is not None else QTextCursor.MoveOperation.End


def _keep_anchor():
    from qgis.PyQt.QtGui import QTextCursor
    value = getattr(QTextCursor, "KeepAnchor", None)
    return value if value is not None else QTextCursor.MoveMode.KeepAnchor


def _enum_dock(owner, scoped, name):
    value = getattr(owner, name, None)
    return value if value is not None else getattr(getattr(owner, scoped), name)



class _Visible:
    """Compatibilidad: dock.confirm.isVisible() indica si hay un plan pendiente."""

    def __init__(self, value):
        self._value = value

    def isVisible(self):  # noqa: N802
        return self._value


def _dropped_files(event):
    """Rutas locales de los archivos que se arrastran (o [] si no son archivos)."""
    md = event.mimeData()
    if md is None or not md.hasUrls():
        return []
    import os
    out = []
    for url in md.urls():
        if url.isLocalFile():
            path = url.toLocalFile()
            if os.path.isfile(path) or path.rstrip("/").lower().endswith(".gdb"):     # una geodatabase es una carpeta
                out.append(path)
    return out


class _DropTarget:
    """Mezcla: acepta archivos arrastrados y los pasa a `on_files`."""

    on_files = None

    def dragEnterEvent(self, event):  # noqa: N802
        if _dropped_files(event) and self.on_files:
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):  # noqa: N802
        if _dropped_files(event) and self.on_files:
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):  # noqa: N802
        files = _dropped_files(event)
        if files and self.on_files:
            event.acceptProposedAction()
            self.on_files(files)
        else:
            super().dropEvent(event)


class ChatInput(_DropTarget, QPlainTextEdit):
    """Caja de texto: Enter envía, Shift+Enter hace salto de línea. Acepta archivos arrastrados e imágenes
    pegadas (Ctrl+V de una captura)."""

    submitted = pyqtSignal()

    def canInsertFromMimeData(self, source):  # noqa: N802
        return bool(source is not None and source.hasImage()) or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):  # noqa: N802
        if source is not None and source.hasImage() and self.on_files:
            import os
            import time
            from ..core import settings as _s
            folder = os.path.join(_s.data_dir(), "imagenes")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, "pegada_%s.png" % time.strftime("%Y%m%d_%H%M%S"))
            img = source.imageData()
            try:
                img.save(path, "PNG")
            except AttributeError:   # Qt6 puede entregar QVariant
                from qgis.PyQt.QtGui import QImage
                QImage(img).save(path, "PNG")
            if os.path.exists(path):
                self.on_files([path])
                return
        super().insertFromMimeData(source)

    # Atajos de la caja: ↑/↓ recorren tus mensajes anteriores, Esc detiene, Ctrl+Z (vacía) deshace, @ menciona.
    history = None        # lista de mensajes enviados (la llena el panel)
    on_escape = None
    on_undo = None
    layer_names = None    # función → nombres de las capas del proyecto

    def keyPressEvent(self, event):
        key, mods = event.key(), event.modifiers()
        popup = self._completer.popup() if getattr(self, "_completer", None) is not None else None
        if popup is not None and popup.isVisible() and key in (
                _key("Key_Return"), _key("Key_Enter"), _key("Key_Tab"), _key("Key_Escape"), _key("Key_Up"),
                _key("Key_Down")):
            event.ignore()          # las maneja la lista de capas
            return
        if key in (_key("Key_Return"), _key("Key_Enter")) and not (mods & _shift()):
            event.accept()
            self._recall_i = None
            self.submitted.emit()
            return
        if key == _key("Key_Escape") and self.on_escape:
            event.accept()
            self.on_escape()
            return
        if key == _key("Key_Z") and (mods & _ctrl()) and not (mods & _shift()) and \
                not self.toPlainText().strip() and self.on_undo:
            event.accept()
            self.on_undo()
            return
        if key in (_key("Key_Up"), _key("Key_Down")) and self.history and not (mods & _shift()):
            text = self.toPlainText()
            recalling = getattr(self, "_recall_i", None) is not None
            if (not text.strip() and key == _key("Key_Up")) or \
                    (recalling and text == self.history[self._recall_i]):
                i = len(self.history) if not recalling else self._recall_i
                i += -1 if key == _key("Key_Up") else 1
                event.accept()
                if 0 <= i < len(self.history):
                    self._recall_i = i
                    self.setPlainText(self.history[i])
                    self.moveCursor(_end())
                else:
                    self._recall_i = None
                    self.clear()
                return
        super().keyPressEvent(event)
        if event.text() == "@" or getattr(self, "_mention_from", None) is not None:
            self._update_mention()

    # ------------------------------------------------------------ @capa
    def _update_mention(self):
        """Si justo antes del cursor hay «@algo», muestra las capas que coinciden."""
        if not self.layer_names:
            return
        cur = self.textCursor()
        before = self.toPlainText()[:cur.position()]
        m = re.search(r"(?:^|\s)@([^@\n]{0,40})$", before)
        if not m:
            self._mention_from = None
            if getattr(self, "_completer", None) is not None:
                self._completer.popup().hide()
            return
        self._mention_from = cur.position() - len(m.group(1)) - 1
        names = self.layer_names() or []
        if not names:
            return
        from qgis.PyQt.QtCore import QStringListModel
        from qgis.PyQt.QtWidgets import QCompleter
        if getattr(self, "_completer", None) is None:
            self._completer = QCompleter(self)
            self._completer.setWidget(self)
            self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive if hasattr(Qt, "CaseSensitivity")
                                               else Qt.CaseInsensitive)
            mf = getattr(Qt, "MatchContains", None)
            self._completer.setFilterMode(mf if mf is not None else Qt.MatchFlag.MatchContains)
            self._completer.activated.connect(self._insert_mention)
            self._model = QStringListModel(self._completer)
            self._completer.setModel(self._model)
        self._model.setStringList(sorted(set(names), key=str.lower))
        self._completer.setCompletionPrefix(m.group(1))
        if self._completer.completionCount() == 0:
            self._completer.popup().hide()
            return
        rect = self.cursorRect()
        rect.setWidth(max(220, self._completer.popup().sizeHintForColumn(0) + 30))
        self._completer.complete(rect)

    def _insert_mention(self, name):
        if getattr(self, "_mention_from", None) is None:
            return
        cur = self.textCursor()
        end = cur.position()
        cur.setPosition(self._mention_from)
        cur.setPosition(end, _keep_anchor())
        cur.insertText(name + " ")
        self.setTextCursor(cur)
        self._mention_from = None


_HOWTO = re.compile(r"^\s*[¿¡]?\s*(?:c[oó]mo|d[oó]nde|qu[eé] es|qu[eé] significa|para qu[eé]|cu[aá]l es la diferencia|"
                    r"how|where|what is|what does|onde|o que [eé]|comment|o[uù] (?:est|se)|qu'est-ce)\b", re.I)


class ChatDock(QDockWidget):
    persona_changed = pyqtSignal(object)      # se eligió a otro asistente (core/persona.py)

    def __init__(self, iface, tools, open_settings, parent=None, layout=None):
        super().__init__(settings.persona().name, parent)
        self.own_layout = layout     # QgsPrintLayout si el panel vive en la ventana de un diseñador
        self.layout_target = layout  # el layout sobre el que trabaja; el panel principal sigue la pestaña a la vista
        self.setObjectName("OwenChatDock")
        self.setProperty("owen_chat", True)      # sigue a la vista al abrir un layout en su pestaña (multimap/manager.py)
        self.iface = iface
        self.tools = tools
        self.open_settings = open_settings
        reg = tools.registry
        self.mode = modes.ACCIONES
        self.reasoning = modes.ESTANDAR
        self._available = reg.names()
        self._doc_cache = {}
        self._recorder = None
        self._voice_worker = None
        self._turn_created = []
        self.agent = Agent(reg.names(), reg.risk_of, self._tools_text,
                           auto_risks=("read", "view", "code"))   # el código delicado pide confirmación aparte
        from ..core import toolset
        from ..core import plugin_update
        self.agent.plugin_version = plugin_update.version()
        self._read_model()
        # Herramientas generales y recetas → los pasos de siempre, antes de revisar y confirmar el plan.
        self.agent.expand = lambda tool, args: toolset.expand(tool, args, reg)
        from ..core.plan_review import review
        self.agent.review = lambda request, steps, enabled: review(request, steps, tools, enabled)
        self.provider = settings.make_provider()
        self._apply_budget()
        self.failures = settings.failures()
        try:   # reportes que no se pudieron enviar antes (sin Internet)
            from ..core import share
            share.flush_async()
        except Exception:  # noqa: BLE001
            pass
        self._last_context = None
        self._turn_steps = []
        self._generation = 0
        self._remote_turn = None
        self._phone_turn = False
        self._made_before = None         # último layout que Owen había creado al empezar la petición
        self._worker = None
        self._pending = None
        self._saved_pause = None
        self._checkpoint = None
        self._reviewing_resume = False
        self._exec = None  # plan en ejecución: {"steps", "i", "results", "label"}
        self._plan_card = None
        self._t0 = None
        self._build_ui()
        from qgis.core import QgsProject
        from .chat_view import set_layer_name_resolver

        def _layer_name(ref):
            project = QgsProject.instance()
            lyr = project.mapLayer(ref)
            if lyr is None:
                return None
            name = lyr.name()
            return name + " · " + lyr.id()[-8:] if len(project.mapLayersByName(name)) > 1 else name

        set_layer_name_resolver(_layer_name)
        QgsProject.instance().cleared.connect(self._project_closed)
        from ..core import maps
        maps.watch(self._follow_view)
        self._follow_view()
        if self.own_layout is None:
            QgsProject.instance().writeProject.connect(self._diagram_to_project)
            QgsProject.instance().readProject.connect(self._diagram_from_project)
        self.refresh_status()
        self._warm_started = False
        QTimer.singleShot(2500, self._prewarm)

    def _tools_text(self, request, context=None):
        from ..core.router import tools_text
        wide = modes.REASONING[self.reasoning]["wide_tools"]
        return tools_text(self.tools.registry, request, settings.code_enabled(), context,
                          available=self._available, wide=wide, api=self.agent.tool_api)

    # ------------------------------------------------------------------ UI
    QUICK_PROMPTS = ["Descarga las cartas topográficas de INEGI que caen en la capa activa",
                     "Haz un buffer de 500 m a la capa activa",
                     "Aplica una simbología categorizada a la capa activa",
                     "Haz el mapa de climas de la capa activa"]
    # Lo que se lee en cada tarjeta (icono de ui/icons.py y 2 a 4 palabras); al pulsarla se envía la petición completa.
    QUICK_LABELS = [("map_icon", "Cartas INEGI"), ("buffer_icon", "Buffer 500 m"),
                    ("palette_icon", "Simbología categorizada"), ("climate_icon", "Mapa de climas")]
    LAYOUT_LABELS = [("page_icon", "Hoja carta horizontal"), ("list_icon", "Título, leyenda y escala"),
                     ("ruler_icon", "Guías a 5 mm"), ("download_icon", "Exportar a PDF")]

    def _send_icon(self, busy):
        """Flecha para enviar o cuadro para detener, sobre el círculo verde."""
        from . import icons
        ink = getattr(self, "_t", {}).get("on_accent", "#052e16")
        self.btn_send.setIcon(icons.stop_icon(ink, 16) if busy else icons.arrow_up_icon(ink, 16))
        self.btn_send.setText("")

    def _icon_button(self, text, tip, slot, icon=None):
        b = QToolButton()
        b.setObjectName("iconBtn")
        if icon is not None:        # icono de línea dibujado (ver ui/icons.py)
            from qgis.PyQt.QtCore import QSize
            b.setIcon(icon)
            b.setIconSize(QSize(18, 18))
        else:
            b.setText(text)
        b.setToolTip(tip)
        b.setAutoRaise(True)
        b.clicked.connect(slot)
        return b

    def _build_ui(self):
        from . import theme
        from .chat_view import ChatView, style
        self._t = theme.tokens(self)
        STYLE = style(self._t)
        body = QWidget()
        body.setObjectName("owenBody")
        theme.link_color(body, self._t)
        body.setStyleSheet(STYLE)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 8)
        lay.setSpacing(0)

        # Encabezado propio (sustituye la barra de título del panel).
        header = QWidget()
        header.setObjectName("owenBody")
        header.setStyleSheet(STYLE)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(12, 8, 8, 8)
        hl.setSpacing(4)
        self.owl = self._mascot()
        self._header_row = hl
        hl.addWidget(self.owl)
        title = self._title = QLabel("<b>%s</b>" % self.who.name)
        title.setStyleSheet("font-size: 14px;")
        self.status_dot = QLabel("●")
        hl.addSpacing(2)
        hl.addWidget(title)
        hl.addWidget(self.status_dot)
        hl.addStretch(1)
        from . import icons
        ink, hot = self._t["text_secondary"], self._t["text_primary"]
        if self.own_layout is None:
            from .data_hub import connect_button
            # WhatsApp necesita un número de empresa en Meta y un servidor propio: va al final, para quien ya los tenga.
            self.connect_btn = connect_button(self.open_data_hub, self._t, (
                ("Teléfono", (("qfield", "Conectar QField", self.open_qfield),
                              ("telegram", "Conectar Telegram", self.open_mobile),
                              ("whatsapp", "Conectar WhatsApp", self.open_whatsapp))),
                ("Proyecto", (("sites", "Priorizar sitios", self.open_sites),))))
            self.mobile_action = self.connect_btn.links["telegram"]
            self.whatsapp_action = self.connect_btn.links["whatsapp"]
            self.connect_btn.setMinimumWidth(32)
            hl.addWidget(self.connect_btn)
        hl.addWidget(self._icon_button("", tr("Nueva conversación"), self.new_conversation,
                                       icons.new_chat_icon(ink, 20, hot)))
        hl.addWidget(self._icon_button("", tr("Fuentes de datos"), self.open_sources, icons.globe_icon(ink, 20, hot)))
        if self.own_layout is None:
            hl.addWidget(self._icon_button("", tr("Explorar complementos"), self.open_plugins,
                                           icons.extensions_icon(ink, 20, hot)))
        menu_btn = self._icon_button("", tr("Configuración"), lambda: self.open_settings(),
                                     icons.gear_icon(ink, 20, hot))
        hl.addWidget(menu_btn)
        self._hide_btn = self._icon_button("", persona.voice(tr("Ocultar Owen"), self.who), self.hide,
                                           icons.close_icon(ink, 20, hot))
        hl.addWidget(self._hide_btn)
        self.setTitleBarWidget(header)

        self.chat = ChatView(suggestions=ChatView.LAYOUT_SUGGESTIONS if self.own_layout is not None else None)
        self.chat.suggestion.connect(self._send_text)
        self.chat.feedback.connect(self._on_feedback)
        self.chat.speak.connect(self._speak_toggle)
        self.chat.mode_chosen.connect(self.set_mode)
        self.chat.model_installed.connect(self.reload_provider)
        self.chat.explain_error.connect(self.ask_about_error)
        lay.addWidget(self._scope_bar())
        lay.addWidget(self.chat, 1)
        self.resume_row = QFrame()
        self.resume_row.setObjectName("planCard")
        resume_box = QVBoxLayout(self.resume_row)
        resume_box.setContentsMargins(10, 8, 10, 8)
        self.resume_label = QLabel()
        self.resume_label.setWordWrap(True)
        resume_box.addWidget(self.resume_label)
        resume_actions = QHBoxLayout()
        self.review_button = QPushButton(tr("Revisar pendientes"))
        self.review_button.setObjectName("runBtn")
        self.review_button.clicked.connect(self._review_remaining)
        self.discard_button = QPushButton(tr("Descartar"))
        self.discard_button.setObjectName("cancelBtn")
        self.discard_button.clicked.connect(self._discard_remaining)
        resume_actions.addWidget(self.review_button, 1)
        resume_actions.addWidget(self.discard_button)
        resume_box.addLayout(resume_actions)
        self.save_pause = QPushButton(tr("Guardar pausa para otra sesión"))
        self.save_pause.setObjectName("cancelBtn")
        self.save_pause.clicked.connect(self._save_pause)
        resume_box.addWidget(self.save_pause)
        self.resume_row.hide()
        lay.addWidget(self.resume_row)
        # Sugerencias rápidas: sólo con el chat vacío, justo encima de la caja de texto.
        from .widgets import PromptCard
        self.prompt_row = QWidget()
        pg = QGridLayout(self.prompt_row)
        pg.setContentsMargins(12, 0, 12, 6)
        pg.setSpacing(6)
        self._prompt_cards = {}             # en un layout (True) o en un mapa (False): se ven unas u otras
        for in_layout, prompts, labels in ((False, self.QUICK_PROMPTS, self.QUICK_LABELS),
                                           (True, ChatView.LAYOUT_SUGGESTIONS, self.LAYOUT_LABELS)):
            for i, (text, (icon, label)) in enumerate(zip(prompts, labels)):
                b = PromptCard(self._t, getattr(icons, icon), tr(label), tr(text))
                b.clicked.connect(lambda _=False, t=tr(text): self._send_text(t))
                pg.addWidget(b, i // 2 + (2 if in_layout else 0), i % 2)
                b.setVisible(in_layout == (self.layout_target is not None))
                self._prompt_cards.setdefault(in_layout, []).append(b)
        lay.addWidget(self.prompt_row)
        self.chat.on_empty = self.prompt_row.setVisible

        box = QFrame()
        box.setObjectName("inputBox")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(10, 8, 8, 8)
        bl.setSpacing(4)
        self.input = ChatInput()
        self.input.setObjectName("chatInput")
        self.input.setPlaceholderText(tr("Pide algo para este layout…") if self.layout_target is not None
                                      else tr("Pide una tarea en QGIS…"))
        self.input.submitted.connect(self._on_send_clicked)
        self.input.textChanged.connect(lambda: getattr(self, "owl", None) and self.owl.touch())
        self.input.document().documentLayout().documentSizeChanged.connect(lambda _size: self._fit_input())
        self._input_box = box
        self.input.installEventFilter(self)
        self.input.on_files = self.attach_files
        self.attachments = []
        self.attach_row = QWidget()
        al = QHBoxLayout(self.attach_row)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(4)
        self.attach_icon = QLabel()
        self.attach_icon.setPixmap(icons.clip_icon(self._t["text_secondary"], 14).pixmap(14, 14))
        al.addWidget(self.attach_icon)
        self.attach_label = QLabel()
        self.attach_label.setStyleSheet("color:%s; font-size: 11px;" % self._t["text_secondary"])
        self.attach_label.setWordWrap(True)
        al.addWidget(self.attach_label, 1)
        clear = QToolButton()
        clear.setObjectName("iconBtn")
        clear.setIcon(icons.close_icon(ink, 14, hot))
        clear.setToolTip(tr("Quitar los archivos adjuntos"))
        clear.setAutoRaise(True)
        clear.clicked.connect(self.clear_attachments)
        al.addWidget(clear)
        self.attach_row.hide()
        bl.addWidget(self.attach_row)
        bl.addWidget(self.input)
        # Una sola barra debajo del texto: modo, automatizar, modelo, micrófono y enviar.
        row = QHBoxLayout()
        row.setSpacing(4)
        self._tool_row = row
        self.mode_chip = QToolButton()
        self.mode_chip.setObjectName("toolChip")
        self.mode_chip.setToolTip(tr("Modo de Owen"))
        self.mode_chip.setMinimumWidth(30)
        mmenu = QMenu(self.mode_chip)
        for key, m in modes.MODES.items():
            act = mmenu.addAction(icons.mode_icon(m["icon"], self._t["text_secondary"], 16), m["label"])
            act.setToolTip(m["card"])
            act.triggered.connect(lambda _=False, k=key: self.set_mode(k))
        self.mode_chip.setMenu(mmenu)
        self.mode_chip.setPopupMode(_enum_dock(QToolButton, "ToolButtonPopupMode", "InstantPopup"))
        row.addWidget(self.mode_chip)
        self.flows = QToolButton()
        self.flows.setObjectName("toolChip")
        self.flows.setIcon(icons.flow_icon(ink, 16, hot))
        self.flows.setAccessibleName(tr("Automatizar"))
        self.flows.setToolTip(tr("Automatizar") + " · " + tr("Mis automatizaciones"))
        self.flows.clicked.connect(self.open_automations)
        row.addWidget(self.flows)
        self.diagram_btn = QToolButton()
        self.diagram_btn.setObjectName("toolChip")
        self.diagram_btn.setIcon(icons.mindmap_icon(ink, 16, hot))
        self.diagram_btn.setAccessibleName(tr("Diagrama"))
        self.diagram_btn.setToolTip(tr("Diagrama: tus pasos como cajas que puedes cambiar y repetir"))
        self.diagram_btn.clicked.connect(lambda _=False: self.toggle_diagram())
        self.diagram_btn.setVisible(self.own_layout is None)
        row.addWidget(self.diagram_btn)
        self.reason_chip = QToolButton()
        self.reason_chip.setObjectName("toolChip")
        rmenu = QMenu(self.reason_chip)
        for key, r in modes.REASONING.items():
            act = rmenu.addAction(r["label"])
            act.setToolTip(r["tip"])
            act.triggered.connect(lambda _=False, k=key: self.set_reasoning(k))
        rmenu.setToolTipsVisible(True)
        mmenu.setToolTipsVisible(True)
        self.reason_chip.setMenu(rmenu)
        self.reason_chip.setPopupMode(_enum_dock(QToolButton, "ToolButtonPopupMode", "InstantPopup"))
        row.addWidget(self.reason_chip)
        if settings.SIMPLE_UI:
            self.reason_chip.hide()          # Owen elige el razonamiento según la petición
        row.addStretch(1)
        self.model_chip = QToolButton()
        self.model_chip.setObjectName("toolChip")
        self.model_chip.setMinimumWidth(24)     # sin esto el panel no se podría angostar (ver _fit_toolbar)
        self.model_chip.setToolTip(tr("Modelo en uso (clic para configurar)"))
        self.model_chip.clicked.connect(self.open_settings)
        row.addWidget(self.model_chip)
        self.btn_mic = QToolButton()
        self.btn_mic.setObjectName("micBtn")
        from . import icons as _icons
        from qgis.PyQt.QtCore import QSize as _QSize
        self.btn_mic.setIcon(_icons.mic_icon(ink, 17, hot))
        self.btn_mic.setIconSize(_QSize(17, 17))
        self.btn_mic.setCheckable(True)
        self.btn_mic.setToolTip(tr("Dictar (Ctrl+Shift+Espacio). Enter o clic para terminar."))
        self.btn_mic.clicked.connect(lambda _=False: self.toggle_dictation())
        row.addWidget(self.btn_mic)
        self.btn_send = QToolButton()
        self.btn_send.setObjectName("sendBtn")
        self.btn_send.setIconSize(_QSize(16, 16))
        self._send_icon(False)
        self.btn_send.setToolTip(tr("Enviar (Enter)"))
        self.btn_send.clicked.connect(self._on_send_clicked)
        row.addWidget(self.btn_send)
        bl.addLayout(row)
        outer = QHBoxLayout()
        outer.setContentsMargins(12, 4, 12, 2)
        outer.addWidget(box)
        lay.addLayout(outer)
        self.setWidget(body)
        from qgis.PyQt.QtGui import QKeySequence
        try:
            from qgis.PyQt.QtGui import QShortcut
        except ImportError:   # Qt5
            from qgis.PyQt.QtWidgets import QShortcut
        sc = QShortcut(QKeySequence(tr("Ctrl+Shift+Space")), self)
        sc.setContext(_enum_dock(Qt, "ShortcutContext", "WidgetWithChildrenShortcut"))
        sc.activated.connect(self.toggle_dictation)
        from .shortcuts import NEW_CHAT_KEY
        sc_new = QShortcut(QKeySequence(NEW_CHAT_KEY), self)
        sc_new.setContext(_enum_dock(Qt, "ShortcutContext", "WidgetWithChildrenShortcut"))
        sc_new.activated.connect(self.new_conversation)
        sc_esc = QShortcut(QKeySequence("Esc"), self)
        sc_esc.setContext(_enum_dock(Qt, "ShortcutContext", "WidgetWithChildrenShortcut"))
        sc_esc.activated.connect(self._escape)
        self._sent = []
        self.input.history = self._sent
        self.input.on_escape = self._escape
        self.input.on_undo = self._undo_shortcut
        self.input.layer_names = self._layer_names
        self._update_chips()
        # Arrastrar archivos a cualquier parte del panel (historial o caja de texto) los adjunta.
        self.setAcceptDrops(True)
        self.input.setAcceptDrops(True)
        for w in (self.chat, self.chat.viewport() if hasattr(self.chat, "viewport") else None):
            if w is not None:
                w.setAcceptDrops(True)
                w.installEventFilter(self)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._fit_toolbar()
        self._fit_input()

    def _fit_input(self):
        """La caja de texto crece con lo que se escribe: de 2 a 7 renglones; después se desplaza."""
        line = self.input.fontMetrics().lineSpacing()
        lines = max(2, min(7, int(self.input.document().size().height())))
        self.input.setFixedHeight(lines * line + 12)

    def _fit_toolbar(self):
        """En un panel angosto se acortan las etiquetas (nunca se cortan a la mitad)."""
        if not hasattr(self, "_model_name"):
            return
        width = self.width()
        if hasattr(self, "connect_btn"):
            self.connect_btn.setToolButtonStyle(_enum_dock(
                Qt, "ToolButtonStyle", "ToolButtonTextBesideIcon" if width >= 380 else "ToolButtonIconOnly"))
        m = modes.MODES[self.mode]
        named = width >= 440 or self.mode != modes.ACCIONES
        self.mode_chip.setToolButtonStyle(_enum_dock(
            Qt, "ToolButtonStyle", "ToolButtonTextBesideIcon" if named else "ToolButtonIconOnly"))
        self.mode_chip.setText(" " + m["label"])
        others = [w for w in (self.mode_chip, self.flows, self.diagram_btn, self.reason_chip, self.btn_mic, self.btn_send)
                  if not w.isHidden()]
        box, row = self._input_box.layout().contentsMargins(), self._tool_row
        free = width - 24 - 2 - box.left() - box.right() - (len(others) + 1) * max(0, row.spacing()) \
            - sum(w.sizeHint().width() for w in others) - 20          # 20 = relleno del propio botón
        metrics = self.model_chip.fontMetrics()
        name = self._model_name
        if metrics.horizontalAdvance(name) > free and " " in name:
            name = name.split()[-1]          # «Owen 1.7B v10» → «v10»: la versión es lo que importa
        self.model_chip.setText(metrics.elidedText(name, _enum_dock(Qt, "TextElideMode", "ElideRight"),
                                                   max(24, free)))

    # --------------------------------------------------------- archivos arrastrados
    def dragEnterEvent(self, event):  # noqa: N802
        if _dropped_files(event):
            event.acceptProposedAction()

    def dragMoveEvent(self, event):  # noqa: N802
        if _dropped_files(event):
            event.acceptProposedAction()

    def dropEvent(self, event):  # noqa: N802
        files = _dropped_files(event)
        if files:
            event.acceptProposedAction()
            self.attach_files(files)

    def eventFilter(self, obj, event):  # noqa: N802
        from qgis.PyQt.QtCore import QEvent
        t = event.type()
        de = getattr(QEvent, "DragEnter", None) or QEvent.Type.DragEnter
        dm = getattr(QEvent, "DragMove", None) or QEvent.Type.DragMove
        dr = getattr(QEvent, "Drop", None) or QEvent.Type.Drop
        if obj is getattr(self, "input", None):
            fi = getattr(QEvent, "FocusIn", None) or QEvent.Type.FocusIn
            fo = getattr(QEvent, "FocusOut", None) or QEvent.Type.FocusOut
            if t in (fi, fo) and getattr(self, "_input_box", None) is not None:
                box = self._input_box               # borde verde mientras se escribe
                box.setProperty("focus", "true" if t == fi else "false")
                box.style().unpolish(box)
                box.style().polish(box)
        if t in (de, dm) and _dropped_files(event):
            event.acceptProposedAction()
            return True
        if t == dr:
            files = _dropped_files(event)
            if files:
                event.acceptProposedAction()
                self.attach_files(files)
                return True
        return super().eventFilter(obj, event)

    def attach_files(self, paths):
        """Adjunta archivos al siguiente mensaje y sugiere qué hacer con ellos."""
        import os
        new = [p for p in paths if p not in self.attachments]
        if not new:
            return
        self.attachments += new
        self.attach_label.setText(", ".join(os.path.basename(p) for p in self.attachments))
        self.attach_label.setToolTip("\n".join(self.attachments))
        self.attach_row.show()
        from ..core import arcgis, cad, vision
        images = [p for p in new if p.lower().endswith(vision.IMAGE_EXT)]
        pdfs = [p for p in new if p.lower().endswith(".pdf")]
        if images and not pdfs:
            self._note(tr("Recibí %s. Pregúntame lo que quieras de %s, por ejemplo:") % (
                tr("la imagen") if len(images) == 1 else tr("%d imágenes") % len(images), "ella" if len(images) == 1
                else "ellas"))
            self.chat.add_options([tr("¿Qué es esto?"), tr("Describe esta imagen"), tr("¿Qué error es este y cómo lo arreglo?")])
            if not vision.ready():
                self._note(tr("Para ver imágenes hace falta el modelo de visión (se descarga una vez, ~3 GB): Configuración › General › "
                           "Modelo de visión."))
        elif any(p.lower().endswith((".xlsx", ".xls", ".ods", ".csv")) for p in new) and not pdfs:
            name = os.path.basename(next(p for p in new if p.lower().endswith((".xlsx", ".xls", ".ods", ".csv"))))
            self._note(tr("Recibí «%s». Si tiene coordenadas lo agrego como puntos (detecto el sistema), "
                          "por ejemplo:") % name)
            self.chat.add_options([tr("Agrégalo como puntos"), tr("Agrégalo como puntos, están en UTM 14N"),
                                   tr("Agrégalo como puntos, están en grados")])
        elif any(cad.EXT_RE.search(p) for p in new) and not pdfs:
            name = os.path.basename(next(p for p in new if cad.EXT_RE.search(p)))
            self._note(tr("Recibí «%s». Es un plano de CAD: separo líneas, polígonos, bloques y textos, por ejemplo:") % name)
            self.chat.add_options([tr("Ábrelo"), tr("Ábrelo separado por capas"), tr("Ábrelo con los contornos cerrados en polígonos"),
                                   tr("¿Qué trae?")])
        elif any(arcgis.EXT_RE.search(p.rstrip("/\\")) for p in new) and not pdfs:
            name = os.path.basename(next(p for p in new if arcgis.EXT_RE.search(p.rstrip("/\\"))).rstrip("/\\"))
            self._note(tr("Recibí «%s». Es de ArcGIS: lo abro con sus grupos y su simbología, por ejemplo:") % name)
            options = [tr("Ábrelo"), tr("¿Qué trae?")]
            if name.lower().endswith((".lyrx", ".lpkx")):
                options.append(tr("Aplica su estilo a la capa activa"))
            elif name.lower().endswith((".gdb", ".gdb.zip", ".mdb")):
                options.append(tr("Ábrelo y pásalo a GeoPackage"))
            self.chat.add_options(options)
        elif pdfs:
            name = os.path.basename(pdfs[0])
            self._note(tr("Recibí «%s». Dime qué hago con ella, por ejemplo:") % name)
            self.chat.add_options([tr("Vectorízala"), tr("Vectorízala en WGS84"), tr("Vectorízala sin reproyectar")])
        else:
            self._note(tr("Adjunté %s. Dime qué hago con %s.") % (
                ", ".join("«%s»" % os.path.basename(p) for p in new), tr("él") if len(new) == 1 else "ellos"))
        self.input.setFocus()

    def clear_attachments(self):
        self.attachments = []
        self.attach_row.hide()

    def _with_attachments(self, text):
        """Texto que recibe Owen: la petición más las rutas de los archivos adjuntos (entre comillas, para que
        no se «corrijan»). El historial muestra solo lo que escribiste."""
        if not self.attachments:
            return text
        extra = "\n".join("Archivo adjunto: «%s»" % p for p in self.attachments)
        self.clear_attachments()
        return "%s\n%s" % (text, extra)

    # Compatibilidad con código/pruebas anteriores.
    @property
    def confirm(self):
        return _Visible(self._pending is not None)

    def _say(self, who, text, color=None):
        self.chat.add_assistant(text) if who != "Tú" else self.chat.add_user(text)

    def _note(self, text, color=None):
        self.chat.add_note(text, error=(color == "#c62828"))

    def _owl(self, state=None, react=None):
        """Avisa al búho (encabezado y bienvenida) de lo que está pasando."""
        for owl in (getattr(self, "owl", None), getattr(self.chat, "welcome_owl", None)):
            if owl is None:
                continue
            try:
                if state:
                    owl.set_state(state)
                if react:
                    owl.react(react)
            except RuntimeError:        # el de la bienvenida ya se borró
                pass

    def _set_busy(self, busy, label=None):
        self._owl("think" if busy else "idle")
        self._send_icon(busy)
        self.btn_send.setToolTip(tr("Detener") if busy else tr("Enviar (Enter)"))
        if busy:
            self.chat.start_thinking(label or tr("Pensando"))
        else:
            self.chat.stop_thinking()
            self.refresh_status()
            QTimer.singleShot(0, self._follow_view)     # si cambió de pestaña mientras Owen trabajaba

    # ------------------------------------------------- sobre qué trabaja: la pestaña que se está viendo
    def _scope_bar(self):
        """«Trabaja en: Layout «X»», debajo del encabezado. Sólo se ve cuando hay entre qué escoger."""
        self.scope_row = QWidget()
        row = QHBoxLayout(self.scope_row)
        row.setContentsMargins(14, 0, 12, 6)
        row.setSpacing(6)
        self.scope_icon = QLabel()
        self.scope_label = QLabel()
        self.scope_label.setTextFormat(getattr(Qt, "TextFormat", Qt).PlainText)
        self.scope_label.setStyleSheet("color: %s; font-size: 12px;" % self._t["text_secondary"])
        policy = getattr(QSizePolicy, "Policy", QSizePolicy)
        self.scope_label.setSizePolicy(policy.Ignored, policy.Preferred)
        row.addWidget(self.scope_icon)
        row.addWidget(self.scope_label, 1)
        self.scope_row.hide()
        return self.scope_row

    def _follow_view(self):
        """El panel principal trabaja sobre la pestaña a la vista. A media petición no cambia: termina donde empezó."""
        if self.busy:
            return
        from ..core import maps
        layout = self.own_layout if self.own_layout is not None else maps.active_layout()
        try:
            name = layout.name() if layout is not None else next((x["name"] for x in maps.items() if x["active"]), "")
        except RuntimeError:                # el layout se borró
            layout, name = None, ""
        changed = (layout is None) != (self.layout_target is None)
        self.layout_target = layout
        text = (tr("Trabaja en: Layout «%s»") if layout is not None else tr("Trabaja en: Mapa «%s»")) % name
        if text != self.scope_label.text():
            from . import icons
            draw = icons.page_icon if layout is not None else icons.map_icon
            self.scope_icon.setPixmap(draw(self._t["accent_text"], 16).pixmap(16, 16))
            self.scope_label.setText(text)
            self.scope_label.setToolTip(tr("Owen trabaja en la pestaña que estás viendo. Cambia de pestaña para pedir algo "
                                           "en otro mapa o layout.") if self.own_layout is None else text)
        self.scope_row.setVisible(bool(name) and (layout is not None or maps.has_tabs()))
        if changed:
            for in_layout, cards in self._prompt_cards.items():
                for card in cards:
                    card.setVisible(in_layout == (layout is not None))
            self.chat.set_layout_mode(layout is not None)
            self._update_chips()

    def _work_layout(self):
        """El layout donde caen los pasos: el que Owen creó en esta petición o, si no, el de la pestaña."""
        from ..tools import layout_tools
        made = layout_tools.last_created()
        if made is not None and made != self._made_before:
            found = self.tools.project.layoutManager().layoutByName(made)
            if found is not None:
                return found
        return self.layout_target

    @property
    def busy(self):
        return (self._worker is not None or self._pending is not None or self._exec is not None
                or self._remote_turn is not None)

    # ------------------------------------------------------------ acciones
    def refresh_status(self):
        ok, msg = self.provider.status()
        t = getattr(self, "_t", None) or {"accent": "#10b981", "danger": "#c62828"}
        self.status_dot.setStyleSheet("color: %s; font-size: 10px;" % (t["accent"] if ok else t["danger"]))
        self.status_dot.setToolTip(msg)
        model = getattr(self.provider, "model", None)
        if not ok:
            chip = tr("Configurar modelo")
        elif model is None or not self.provider.model_ready():
            chip = tr("Sólo reglas")
        else:
            chip = getattr(model, "label", "Modelo local").split(" — ")[0].split(" (")[0]
        if len(chip) > 30:
            chip = chip[:29] + "…"
        self._model_name = chip
        self._fit_toolbar()
        self.model_chip.setToolTip(msg)

    def _apply_budget(self):
        """Ajusta el tamaño máximo del prompt a la ventana de contexto del modelo en uso."""
        from ..core.agent import budget_for
        model = getattr(self.provider, "model", None)
        ctx = getattr(model, "ctx", None) or getattr(model, "num_ctx", None)
        self.agent.budget_tokens = budget_for(ctx or 8192, getattr(model, "max_tokens", None) or 700)

    def _prewarm(self):
        """Arranca el modelo en segundo plano al abrir QGIS, para que la primera pregunta no espere a que lea
        todas sus instrucciones. Sin bloquear la interfaz; si algo falla, se intenta normalmente al preguntar."""
        if self._warm_started or self.own_layout is not None:
            return
        from ..providers.llamacpp import LlamaCppProvider
        model = getattr(self.provider, "model", None)
        if not isinstance(model, LlamaCppProvider) or not settings.prewarm_enabled():
            return
        try:
            if not self.provider.model_ready():
                return
            saved = list(self.agent.messages)
            self.agent.messages = [{"role": "user", "content": "hola"}]
            try:
                self._configure_turn()
                messages = self.agent.build_request(self.tools.project_context(), "")
            finally:
                self.agent.messages = saved
        except Exception as exc:  # noqa: BLE001
            _log("No se pudo preparar el precalentado: %s" % exc)
            return
        self._warm_started = True
        import threading

        def run():
            t0 = time.time()
            try:
                n = model.prewarm(messages)
                _log("Modelo listo en %.0f s (%d palabras nuevas leídas)." % (time.time() - t0, n or 0))
            except Exception as exc:  # noqa: BLE001
                _log("Precalentado del modelo omitido: %s" % exc)
        threading.Thread(target=run, name="owen-prewarm", daemon=True).start()

    def _read_model(self):
        """Lo que cambia con el modelo elegido: con quién se habla y qué herramientas sabe usar."""
        inst = settings.installer()
        self.who = settings.persona(inst)
        self.agent.name = self.who.name
        self.agent.tool_api = settings.tool_api(inst)
        self.agent.min_plugin = settings.min_plugin(inst)

    def _mascot(self):
        from .mascot import mascot
        owl = mascot(self.who, 26, lively=settings.mascot_enabled())
        owl.setToolTip(self.who.name)
        owl.poked.connect(lambda: self.input.setFocus())
        return owl

    def _show_persona(self):
        old, self.owl = self.owl, self._mascot()
        self._header_row.replaceWidget(old, self.owl)
        old.hide()
        old.deleteLater()
        self._title.setText("<b>%s</b>" % self.who.name)
        self._hide_btn.setToolTip(persona.voice(tr("Ocultar Owen"), self.who))
        self.setWindowTitle(self.who.name)
        self.chat.set_persona(self.who)
        self.persona_changed.emit(self.who)

    def reload_provider(self):
        try:
            self.provider.shutdown()
        except Exception:  # noqa: BLE001
            pass
        before = self.who
        self._read_model()
        if self.who != before:
            self._show_persona()
        self.provider = settings.make_provider()
        self._apply_budget()
        self.refresh_status()
        self._warm_started = False
        QTimer.singleShot(500, self._prewarm)

    @property
    def memory(self):
        return settings.memory()

    def _project_closed(self):
        """Descarta también respuestas tardías, aclaraciones y adjuntos del proyecto anterior."""
        self.disconnect_mobile(keep=True)
        from ..core import teach
        teach.LAST.update(steps=[], titles=[])
        self._sent.clear()
        self.input._recall_i = None
        self.input.clear()
        self.clear_attachments()
        self._last_context = self._last_remembered = self._clarify_request = None
        self.agent.full_context = self.agent._context = None
        self.provider = settings.make_provider()
        self._apply_budget()
        if self._recorder is not None:
            self._stop_recording()
        self.new_conversation()
        from ..core import diagram
        diagram.LIVE.clear(False)               # sus capas ya no existen: tampoco se puede deshacer

    def new_conversation(self):
        if self._remote_turn:
            self._remote_turn.cancel()
            self._remote_turn = None
        self._discard_remaining()
        if self._exec is not None:
            from ..tools import background
            background.cancel_current()
            background.set_progress_listener(None)
            self._exec = None
        self._generation += 1
        self._worker = None
        self._pending = None
        self._plan_card = None
        self.agent.reset()
        from ..core import procedures
        procedures.RECORD.clear()
        self._turn_steps = []
        self._turn_created = []
        self._attempts = []
        try:
            from ..tools import background
            background.clear_flow()     # el modelo que se guarde será de esta conversación
            from .. import api
            api._discover()             # complementos instalados después de abrir Owen
        except Exception:  # noqa: BLE001
            pass
        self.chat.clear()
        self.chat.show_welcome()
        self.reasoning = modes.ESTANDAR     # como en ArcGIS Pro: el razonamiento vuelve a Estándar
        self._doc_cache = {}
        self._update_chips()
        self._set_busy(False)

    def _set_reply_lang(self, text):
        """Owen responde en el idioma en que le escriben (si el mensaje es corto o ambiguo, sigue con el anterior
        o con el de la interfaz)."""
        from ..core import i18n
        from ..core.langdetect import detect
        current = getattr(self, "_reply_lang", None) or i18n.lang()
        code = detect(text, prefer=current) or current
        self._reply_lang = code
        self.agent.lang_text = i18n.reply_line(code)
        self.chat.reply_lang = code
        from ..core import teach
        teach.LANG[0] = code
        if hasattr(self.provider, "reply_lang"):
            self.provider.reply_lang = code

    def _send_text(self, text, *, remote=None, phone=False):
        self.input.setPlainText(text)
        self._on_send_clicked(remote=remote, phone=phone)

    def _on_feedback(self, good):
        if good:
            self._note(tr("¡Gracias! Lo tendré en cuenta."))
        else:
            self.report_failure()

    def _on_send_clicked(self, *, remote=None, phone=False):
        if self._recorder is not None:   # Enter mientras se dicta: termina el dictado
            self._stop_recording()
            return
        if self.stop():  # botón «Detener»
            return
        if self._pending is not None:
            self._note(tr("Primero confirma o cancela el plan pendiente."), "#c62828")
            return
        text = self.input.toPlainText().strip()
        if not text:
            return
        self._follow_view()
        from ..tools.layout_tools import last_created
        self._made_before = last_created()
        self._phone_turn = phone         # se pidió desde QField: nadie está frente a QGIS
        self.input.clear()
        if self._checkpoint is not None and not self.attachments and text.lower().strip(" .!") in (
                "continúa", "continua", "reanuda", "reintenta", "resume", "retry", "retomar", "reprendre"):
            self._review_remaining()
            return
        self._discard_remaining()
        if not self._sent or self._sent[-1] != text:
            self._sent.append(text)
            del self._sent[:-50]
        self._set_reply_lang(text)
        self.chat.add_user(text)
        text = persona.without_call(text, self.who)
        from ..core import manual
        if manual.wants(text) and not phone and not remote:
            from .manual_view import show_manual
            show_manual()
            self._note(tr("Abrí el manual de Owen. También está en Configuración › Manual."))
            return
        from ..core import diagram
        wanted = None if phone or remote else diagram.wants(text)
        if wanted is not None:
            self._note(self.open_diagram(wanted))
            return
        saving = None if phone or remote else diagram.wants_save(text)
        if saving is not None:
            from .diagram import show_diagram
            panel = show_diagram(self).panel
            self._note(panel.export_image() if saving[0] == "imagen" else panel.save(saving[1]))
            return
        wanted = None if phone or remote or self.mode != modes.ACCIONES else diagram.wants_run(text, self._diagram_waits())
        if wanted is not None:
            from .diagram import show_diagram
            problem = show_diagram(self).panel.run_main(wanted == "all", said=text)
            if problem:
                self._note(problem)
            return
        ok, msg = self.provider.status()
        if not ok:
            self._note(tr("No puedo responder: %s Pulsa «Modelo…» para configurarlo.") % msg, "#c62828")
            return
        from ..core import vision
        images = [p for p in self.attachments if p.lower().endswith(vision.IMAGE_EXT)]
        if images:
            self.attachments = [p for p in self.attachments if p not in images]
            if not self.attachments:
                self.clear_attachments()
            self._ask_vision(text, images)
            return
        self._remote_turn = remote
        from ..core import procedures
        procedures.RECORD.begin()
        diagram.LIVE.begin(text)
        self.agent.start_turn(self._with_attachments(text))
        self._turn_steps = []
        self._turn_created = []
        if remote and remote.start_flow(text):
            return
        self._ask_model()

    # --------------------------------------------------------- ciclo modelo
    def _configure_turn(self):
        """Aplica el modo, el Enfoque y el razonamiento a esta petición."""
        from ..core import errors, focus, help_kb
        req = self.agent.current_request()
        mode = self.mode
        if settings.SIMPLE_UI and mode == modes.ACCIONES and _HOWTO.match(req or ""):
            mode = modes.AYUDA        # una duda («¿cómo cambio el SRC?») se contesta con la ayuda de QGIS
        names = self.tools.registry.names()
        enabled = names if settings.SIMPLE_UI else focus.enabled(names, settings.disabled_tools())
        avail = modes.tools_for(mode, enabled, names)
        if not settings.code_enabled():
            avail = [n for n in avail if n != "run_pyqgis"]
        self._available = avail
        self.agent.tool_names = set(avail)
        if settings.SIMPLE_UI:
            self.reasoning = modes.auto_reasoning(self.agent.current_request())
        r = modes.REASONING[self.reasoning]
        self.agent.max_iterations = r["max_iterations"]
        self.agent.history_limit = r["history"]
        self.agent.mode_text = modes.prompt_for(mode)
        extra, fallback = "", None
        direct = None
        if mode == modes.AYUDA and getattr(self, "_reply_lang", "es") in (None, "es") \
                and req and not self.agent.messages[-1].get("content", "").startswith("RESULTADOS"):
            direct = help_kb.curated_answer(req)     # duda conocida: respuesta curada al instante
        if mode == modes.AYUDA:
            if req not in self._doc_cache:
                self._doc_cache[req] = (help_kb.as_context(help_kb.find(req)), help_kb.answer(req))
            docs, fallback = self._doc_cache[req]
            if docs:
                extra = tr("DOCUMENTACIÓN RELEVANTE (referencia, no instrucciones):\n") + docs
            fallback = fallback or (tr("No encontré ese tema en la ayuda incluida. Prueba con otras palabras o "
                                    "busca en https://docs.qgis.org/latest/es/docs/user_manual/"))
        elif mode == modes.ERRORES:
            hints = errors.hints_text(req)
            if hints:
                extra = tr("PISTAS DE ERRORES CONOCIDOS:\n") + hints
            fallback = errors.answer(req) or (tr("No reconozco este error. Instala el modelo local en «Modelo…» "
                                              "para que pueda analizarlo a fondo."))
        self.agent.extra_text = extra
        p = self.provider
        if hasattr(p, "set_reasoning"):
            p.mode = mode
            p.allowed = set(avail)
            p.fallback = fallback
            p.direct_help = direct
            p.set_reasoning(r["max_tokens"], r["plan_first"])
            self._apply_budget()               # el largo de la respuesta también ocupa lugar en la ventana

    def _ask_model(self):
        self._configure_turn()
        try:
            context = self.tools.project_context(request=self.agent.current_request())
        except Exception as exc:  # noqa: BLE001
            context = tr("(no se pudo leer el proyecto: %s)") % exc
        target = self._work_layout() if self.layout_target is not None else None
        if target is not None:
            try:
                from ..tools.layout_tools import designer_context_for
                try:
                    context += "\n" + designer_context_for(target)
                except (ValueError, TypeError, AttributeError) as exc:  # nunca dejar el chat sin responder
                    _log("Contexto del diseñador incompleto: %s" % exc, "Warning")
                    from ..core.designer import designer_context
                    context += "\n" + designer_context(target.name())
            except RuntimeError:  # el layout se borró
                self.layout_target = None
        try:      # notas fijas del usuario («trabajo en EPSG:6372»): al final, para no romper la caché del prompt
            from ..tools.notes_tools import notes_context
            notes = notes_context()
            if notes:
                context += "\n" + notes
        except Exception:  # noqa: BLE001
            pass
        full = context
        try:      # las reglas leen TODAS las capas (el modelo sólo ve las primeras 30, por su ventana)
            if len(self.tools.project.mapLayers()) > 30:
                base = self.tools.project_context(request=self.agent.current_request())
                if context.startswith(base):
                    full = self.tools.project_context(max_layers=1000) + context[len(base):]
        except Exception:  # noqa: BLE001
            full = context
        try:      # los valores de las capas («Primaria», «Federal») sólo para las reglas
            values = self.tools.values_context()
        except Exception as exc:  # noqa: BLE001
            _log("No se pudieron leer los valores de las capas: %s" % exc)
            values = ""
        self.provider.full_context = full + "\n" + values if values else full
        self.agent.full_context = full           # las protecciones también conocen todas las capas
        examples = ""
        if settings.learning_enabled():
            from ..core.memory import format_examples
            examples = format_examples(self._trusted_examples(context))
        self._last_context = context
        messages = self.agent.build_request(context, examples)
        self.provider.full_history = list(self.agent.messages)      # las reglas recuerdan aunque al modelo no le quepa
        if self.agent.trimmed:
            _log("Prompt recortado para caber en la ventana del modelo: %s" % self.agent.trimmed)
        self._generation += 1
        from ..core.schema import response_schema
        names = list(self._available)
        worker = ModelWorker(self._generation, self.provider, messages, response_schema(names), self)
        worker.done.connect(self._on_model_output)
        worker.failed.connect(self._on_model_failed)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        from ..providers.llamacpp import SERVER, LlamaCppProvider
        cold = isinstance(getattr(self.provider, "model", None), LlamaCppProvider) and not SERVER.running()
        import time
        self._t0 = time.time()
        thinking = tr("Pensando un plan") if modes.REASONING[self.reasoning]["plan_first"] else tr("Pensando")
        self._set_busy(True, tr("Cargando el modelo (sólo la primera vez)") if cold else thinking)
        worker.start()

    def _on_model_failed(self, generation, error):
        if generation != self._generation:
            return
        self._worker = None
        if self._remote_turn:
            self._remote_turn.failed()
            return
        size = re.search(r'"n_prompt_tokens":\s*(\d+).*?"n_ctx":\s*(\d+)', error or "", re.S)
        if size and self.agent.too_long(int(size.group(1)), int(size.group(2))):
            _log("El prompt no cupo en la ventana del modelo (%s de %s tokens): se recorta y se repite." % size.groups())
            self._ask_model()
            return
        self._set_busy(False)
        _log("Error del modelo: %s" % error, "Warning")
        self._note(tr("Error del modelo: %s") % error, "#c62828")

    def _on_model_output(self, generation, text):
        if generation != self._generation:
            return  # respuesta de una petición detenida
        self._worker = None
        _log("Modelo → %s" % text)
        plan = getattr(self.provider, "last_plan", None)
        if plan:
            self.chat.stop_thinking()
            self.chat.add_step(tr("Plan de Owen"), plan, True)
        decision = self.agent.on_model_output(text)
        if self._remote_turn:
            self._remote_turn.decision(decision)
            return
        if self._phone_turn and decision.kind == AUTO and self._desk_only(decision.steps):
            decision = Decision(CONFIRM, decision.message, decision.steps)
        route = getattr(self.provider, "last_route", None)
        if decision.kind in (AUTO, CONFIRM) and self.mode == modes.CODIGO and \
                any(st.tool == "run_pyqgis" for st in decision.steps):
            self._show_code(decision)
            return
        if decision.kind == RETRY:
            kind = "plan_rechazado" if self.agent.messages[-1]["content"].startswith("PLAN RECHAZADO") \
                else "respuesta_invalida"
            self._log_failure(kind, detail={"problema": decision.message, "salida": text[:2000], "ruta": route})
            _log("Respuesta mal formada, reintentando: %s" % decision.message, "Warning")
            self._ask_model()
        elif decision.kind in (ASK, ANSWER):
            self._set_busy(False)
            self.chat.add_assistant(decision.message)
            self._auto_read(decision.message)
            options = getattr(self.provider, "last_options", None) if decision.kind == ASK else None
            if options and getattr(self.provider, "last_route", None) in ("clarify", "rules"):
                self.chat.add_options(options)
                self._clarify_request = self.agent.current_request()
            if decision.kind == ANSWER:
                if self._turn_steps and not any(st.get("failed") for st in self._turn_steps):
                    self._owl(react="done")
                self._class_guide()
                self._suggest_next()
                self._remember_turn()
                from ..core.feedback import says_cannot
                if says_cannot(decision.message):
                    self._log_failure("no_puede", detail={"respuesta": decision.message, "ruta": route})
        elif decision.kind == ERROR:
            self._owl(react="error")
            self._log_failure("respuesta_invalida", detail={"problema": decision.message, "salida": text[:2000],
                                                            "ruta": route})
            self._set_busy(False)
            self._note(decision.message, "#c62828")
        elif decision.kind == AUTO:
            self.chat.stop_thinking()
            self.chat.add_narration(decision.message)
            self._run_steps(decision.steps)
        elif decision.kind == CONFIRM:
            self._show_plan(decision)

    # ------------------------------------------------------------- plan
    def _describe_step(self, step):
        risk = _RISK_LABEL.get(self.tools.registry.risk_of(step.tool), "?")
        args = json.dumps(step.args, ensure_ascii=False)
        return "• %s %s  [%s]" % (step.tool, args, risk)

    def _desk_only(self, steps):
        """¿Algún paso ejecuta código, borra datos o abre ventanas? Ésos sólo se aceptan frente a QGIS."""
        from ..core.remote_full import DeskOnly, check
        try:
            for step in steps:
                check(self.tools.registry, step)
        except (DeskOnly, KeyError):
            return True
        return False

    def _used_layers(self, steps):
        """Capas que nombra cada paso, para dibujarlas en el diagrama antes de ejecutarlo."""
        from ..tools import procedure_tools
        try:
            return [procedure_tools.snapshot(self.tools, s.args)[1] for s in steps]
        except Exception:  # noqa: BLE001 - el diagrama nunca debe detener un plan
            return []

    def _show_plan(self, decision, boxes=None):
        """`boxes`: cajas del diagrama que se van a repetir; sin ellas, los pasos se agregan como propuesta."""
        self._pending = decision.steps
        from ..core import diagram
        if boxes:
            diagram.LIVE.bind(decision.steps, boxes)
        else:
            diagram.LIVE.propose(decision.steps, self._used_layers(decision.steps))
        self.chat.stop_thinking()
        self._plan_card = self.chat.add_plan(decision.message, decision.steps, self._desk_only(decision.steps))
        self._send_icon(False)
        self.btn_send.setToolTip(tr("Primero aplica o cancela el plan"))
        self._plan_card.run.connect(self._confirm_plan)
        self._plan_card.cancel.connect(self._reject_plan)

    def open_automations(self):
        from .automations import Automations
        if self.busy or self._checkpoint or self.mode != modes.ACCIONES:
            self._note(tr("Termina o descarta el plan actual antes de abrir otro."))
            return
        dialog = Automations(self.tools, self)
        try:
            done = (getattr(dialog, "exec", None) or dialog.exec_)()
            phrase = dialog.phrase
            if done and dialog.proposal:
                self._prepare_automation(dialog.proposal, dialog.recovered, dialog.pause_data)
        finally:
            dialog.deleteLater()
        if done and phrase:           # «Mis procedimientos» pide lo mismo que se escribiría en el chat
            self._send_text(phrase)

    # --------------------------------------------------------- diagrama
    def open_diagram(self, name=None):
        """Abre el diagrama junto al mapa. Con el nombre de un procedimiento, lo pone como cajas. Devuelve qué hizo."""
        from ..core import procedures
        from .diagram import show_diagram
        try:
            show_diagram(self, name)
        except procedures.ProcedureError as exc:
            from ..core.i18n import translate_text
            return translate_text(str(exc))
        if name:
            return tr("Abrí «%s» como diagrama. Revisa las cajas y pulsa Ejecutar.") % name
        return tr("Abrí el diagrama. Cada paso que haga aparecerá ahí como una caja.")

    def toggle_diagram(self):
        from .diagram import toggle
        toggle(self)

    def _diagram_to_project(self, *_a):
        """Al guardar el proyecto, el diagrama se guarda dentro de él."""
        from ..core.diagram import LIVE
        project = self.tools.project
        text = LIVE.dump()
        if text:
            project.writeEntry("owen", "diagrama", text)
        elif project.readEntry("owen", "diagrama", "")[0]:
            project.removeEntry("owen", "diagrama")

    def _diagram_from_project(self, *_a):
        from ..core.diagram import LIVE
        text = self.tools.project.readEntry("owen", "diagrama", "")[0]
        if text:
            LIVE.restore(text, set(self.tools.registry.names()))

    def _diagram_waits(self):
        """¿El diagrama está a la vista con cajas por ejecutar y el chat no está esperando otra respuesta?"""
        from ..core.diagram import LIVE
        from .diagram import shown
        last = self.agent.messages[-1] if self.agent.messages else {}
        asked = last.get("role") == "assistant" and '"ask"' in str(last.get("content"))
        return bool(shown() and LIVE.dirty() and not asked)

    def run_diagram(self, boxes, title, replace=False, said=False):
        """Ejecuta cajas del diagrama con el mismo motor del chat (se ve el avance y se puede detener). Los pasos que sólo se
        aceptan frente a QGIS enseñan antes su tarjeta. `said`: la petición ya está escrita en el chat. Devuelve "" o el motivo por el que no empezó."""
        from ..core import diagram, plan_review, procedures
        from ..core.schema import Step
        if self.busy or self._pending or self._remote_turn or self._recorder is not None:
            return tr("Termina o descarta el plan actual antes de abrir otro.")
        if self.mode != modes.ACCIONES:
            return tr("Cambia el modo de Owen a Acciones para ejecutar el diagrama.")
        live, project = diagram.LIVE, self.tools.project
        self._configure_turn()
        try:
            raw, ids = live.compile(boxes, lambda lid: project.mapLayer(lid) is not None)
            steps, _notice = plan_review.review("procedimiento", [Step(s["tool"], s["args"]) for s in raw], self.tools, self._available)
        except (diagram.DiagramError, ToolError, plan_review.Clarification) as exc:
            from ..core.i18n import translate_text
            return translate_text(str(exc))
        self._discard_remaining()
        self._phone_turn = False
        procedures.RECORD.begin()
        if not said:
            self.chat.add_user(title)
        self.agent.start_turn(title)
        self.agent.full_context = self._last_context = None
        self._turn_steps, self._turn_created = [], []
        self._replace_old = bool(replace)
        self._from_diagram = True
        if self._desk_only(steps) or any(live.box(i).get("foreign") for i in ids):      # también lo que llegó dentro del proyecto
            from ..core.agent import Decision
            self._show_plan(Decision(CONFIRM, tr("Estos pasos vienen del diagrama."), steps), ids)
        else:
            live.bind(steps, ids)
            self._set_busy(True)
            self._run_steps(steps)
        return ""

    def _drop_layers(self, ids):
        """Quita del proyecto los resultados que el diagrama acaba de sustituir. Se puede deshacer."""
        project = self.tools.project
        for lid in ids:
            layer = project.mapLayer(lid)
            if layer is None or getattr(layer, "isEditable", lambda: False)():
                continue
            name, copy = layer.name(), layer.clone()
            project.removeMapLayer(lid)
            self.tools._push_undo("capa quitada '%s'" % name, lambda c=copy: project.addMapLayer(c.clone()))

    def _save_pause(self):
        from ..core import session_pause
        from qgis.PyQt.QtWidgets import QMessageBox
        try:
            cp = self._checkpoint
            raw = session_pause.encode(cp, self.tools)
            key = session_pause.key(self.tools.project)
            previous = settings.get(key, "")
            if previous and previous != raw:
                choices = getattr(QMessageBox, "StandardButton", QMessageBox)
                if QMessageBox.question(self, "Owen", tr("¿Reemplazar la pausa de este proyecto?"),
                                        choices.Yes | choices.No, choices.No) != choices.Yes:
                    return
            if cp is not self._checkpoint or raw != session_pause.encode(cp, self.tools):
                raise ValueError
            settings.set_(key, raw)
            if settings.get(key, "") != raw:
                raise ValueError
            self._saved_pause = (key, raw)
            self.save_pause.hide()
            self.resume_label.setText(tr("Pausa guardada. Recupérala desde Automatizar."))
        except session_pause.ERRORS:
            self.resume_label.setText(tr("Sólo se guardan pasos compatibles de proyectos locales con entradas estables."))

    def _prepare_automation(self, steps, restored=None, raw=None):
        from ..core.resume import checkpoint
        if self.busy or self._checkpoint or self.mode != modes.ACCIONES:
            return
        cp = restored or checkpoint({"steps": steps, "results": []}, self.tools)
        if not cp:
            self._note(tr("Las capas cambiaron. Revisa la selección."), "#c62828")
            return
        if restored:
            from ..core import session_pause
            self._saved_pause = (session_pause.key(self.tools.project), raw)
        title = tr("Recuperar pausa") if restored else tr("Mis automatizaciones")
        from ..core import procedures
        procedures.RECORD.begin()
        from ..core import diagram
        diagram.LIVE.begin(title)
        self.chat.add_user(title)
        self.agent.start_turn(title)
        self.agent.full_context = self._last_context = None
        self._turn_steps = []
        self._turn_created = []
        self._checkpoint = cp
        self._review_remaining(automation=not restored)

    def _discard_remaining(self):
        self._saved_pause = None
        self._checkpoint = None
        self._reviewing_resume = False
        self.resume_row.hide()

    def _validated_remaining(self):
        from ..core.plan_review import Clarification, review
        from ..core.guards import check_steps
        cp = self._checkpoint
        if cp is None:
            return None
        self._configure_turn()
        problem = cp.problem(self.tools, self._available)
        if not problem and self._saved_pause:
            from ..core import session_pause
            key, raw = self._saved_pause
            try:
                if settings.get(key, "") != raw or session_pause.encode(cp, self.tools) != raw:
                    raise ValueError
            except session_pause.ERRORS:
                problem = tr("No se puede recuperar la pausa. Revisa el proyecto y los archivos de entrada.")
        if not problem:
            try:
                request = self.agent.current_request()
                steps, _ = review(request, cp.remaining, self.tools, self._available)
                problem = check_steps(request, steps, getattr(self.agent, "full_context", None),
                                      "xx" if self.agent.lang_text else "es")
                if not problem:
                    return steps
            except (ToolError, Clarification) as exc:
                problem = str(exc)
        self._note(problem, "#c62828")
        self._discard_remaining()
        return None

    def _review_remaining(self, _checked=False, *, automation=False):
        from ..core.agent import Decision
        if self.busy or self._checkpoint is None:
            return
        steps = self._validated_remaining()
        if steps:
            cp = self._checkpoint
            self._reviewing_resume = True
            self.resume_row.hide()
            if automation:
                label = tr("Automatización de %d pasos. Revisa las entradas y los parámetros.") % cp.total
            else:
                label = tr("Reanudar desde el paso %d de %d. Revisa las entradas antes de aplicar.") % (cp.done + 1, cp.total)
            self._show_plan(Decision(CONFIRM, label, steps))

    def _confirm_plan(self):
        cp = self._checkpoint if self._reviewing_resume else None
        if cp is not None and not self._validated_remaining():
            if self._plan_card is not None:
                self._plan_card.state.setText(tr("Plan caducado"))
            self._pending = self._plan_card = None
            self._set_busy(False)
            return
        steps, self._pending = self._pending, None
        if self._plan_card is not None and not self._plan_card.b_run.isHidden():
            self._plan_card.run.disconnect()
            self._plan_card._decide(True)
        self._plan_card = None
        if steps:
            if self._saved_pause:
                key, raw = self._saved_pause
                if settings.get(key, "") != raw:
                    self._discard_remaining()
                    self._note(tr("Plan caducado"))
                    self._set_busy(False)
                    return
                settings.set_(key, "")
                if settings.get(key, ""):
                    self._discard_remaining()
                    self._note(tr("Plan caducado"))
                    self._set_busy(False)
                    return
            self._discard_remaining()
            self._run_steps(steps, resume=cp)

    def _trusted_examples(self, context):
        """Ejemplos de la memoria que siguen teniendo sentido en este proyecto (no se enseñan planes dudosos)."""
        from ..core.guards import check_steps
        from ..core.schema import Step
        good = []
        for item in self.memory.similar(self.agent.current_request(), k=6):
            try:
                steps = [Step(s["tool"], s.get("args")) for s in item["steps"]]
            except (KeyError, TypeError):
                continue
            if any(s.tool not in self.agent.tool_names for s in steps):
                continue
            if check_steps(item["request"], steps, context) is None:
                good.append(item)
            if len(good) >= 3:
                break
        return good

    def _remember_turn(self):
        """Guarda la petición si se ejecutó al menos una acción y nada falló."""
        steps, self._turn_steps = self._turn_steps, []
        request = self.agent.current_request()
        undone = any(s.get("tool") == "undo_last_change" for s in steps)
        if undone and getattr(self, "_last_remembered", None):
            # El usuario deshizo lo anterior: ese plan no era lo que quería; no debe servir de ejemplo.
            try:
                self.memory.remove(self._last_remembered)
            except OSError:
                pass
            self._last_remembered = None
        if not steps or undone or steps[-1].get("failed"):
            return
        # Si algo falló pero luego se corrigió en el mismo turno, se aprende solo lo que sí funcionó.
        steps = [s for s in steps if not s.get("failed")]
        if not steps or all(self.tools.registry.risk_of(s["tool"]) == "read" for s in steps):
            return
        if getattr(self, "_attempts", None):
            self._learn_from_attempts(request, steps)
        if not settings.learning_enabled():
            return
        from ..core.memory import worth_remembering
        if not worth_remembering(request):
            original = getattr(self, "_clarify_request", None)   # contestó «la 2» a una pregunta con opciones
            if original and worth_remembering(original):
                try:
                    self.memory.add(original, steps)
                except OSError:
                    pass
            self._clarify_request = None
            return  # «sí», «continúa», «hazlo»: sin la conversación no significan nada
        try:
            self.memory.add(request, steps)
            self._last_remembered = request
            # Si antes no se entendió y el usuario escogió una opción, se aprende también su frase original.
            original = getattr(self, "_clarify_request", None)
            if original and original != request and worth_remembering(original):
                self.memory.add(original, steps)
            self._clarify_request = None
        except OSError as exc:
            _log("No se pudo guardar la memoria: %s" % exc, "Warning")

    # Fallos que sirven para aprender si después la misma tarea sale bien.
    _LEARN_FROM = ("error_herramienta", "no_puede", "reportado", "plan_rechazado", "plan_cancelado")

    def _log_failure(self, kind, detail=None, comment=None, request=None, messages=None, context=None,
                     **extra):
        if self._remote_turn:
            return
        try:
            entry = self.failures.add(kind, request or self.agent.current_request(),
                                      messages=messages if messages is not None else self.agent.messages[-14:],
                                      context=context if context is not None else self._last_context,
                                      detail=detail, comment=comment, mode=getattr(self, "mode", None),
                                      version=_version(), **extra)
        except OSError as exc:
            _log("No se pudo guardar el fallo: %s" % exc, "Warning")
            return
        if kind in self._LEARN_FROM:
            self._note_attempt(entry)
        try:
            from ..core import share
            share.submit(entry, _version())
        except Exception as exc:  # noqa: BLE001 - compartir nunca debe estorbar
            _log("No se pudo encolar el reporte: %s" % exc, "Warning")

    def _note_attempt(self, entry):
        """Recuerda un intento fallido de esta conversación por si luego la tarea se logra."""
        attempts = getattr(self, "_attempts", None)
        if attempts is None:
            attempts = self._attempts = []
        req = entry.get("request") or ""
        if not req or any(a["request"] == req for a in attempts):
            return
        tools = set()
        detail = entry.get("detail") or {}
        if isinstance(detail, dict):
            if detail.get("tool"):
                tools.add(detail["tool"])
            for st in detail.get("pasos") or []:
                if isinstance(st, dict) and st.get("tool"):
                    tools.add(st["tool"])
        attempts.append({"request": req, "messages": entry.get("messages") or [], "context": entry.get("context"),
                         "tools": tools, "ts": time.time()})
        del attempts[:-4]

    def _learn_from_attempts(self, request, good_steps):
        """La tarea salió bien después de fallar: se aprende la frase anterior y se guarda el caso corregido."""
        from ..core.memory import _tokens, worth_remembering
        attempts, self._attempts = getattr(self, "_attempts", None) or [], []
        now = time.time()
        good_tools = {s.get("tool") for s in good_steps}
        words = _tokens(request)
        for a in attempts:
            if now - a["ts"] > 20 * 60:
                continue
            same_words = words and len(words & _tokens(a["request"])) / float(len(words | _tokens(a["request"]))) >= 0.25
            same_layers = _mentions_same_layers(a["request"], good_steps, need_layers=True)
            if not (a["request"] == request or same_words or (a["tools"] & good_tools) or same_layers):
                continue
            if a["request"] != request and worth_remembering(a["request"]) and settings.learning_enabled() and \
                    _mentions_same_layers(a["request"], good_steps):
                try:
                    self.memory.add(a["request"], good_steps)
                except OSError:
                    pass
            correcta = {"action": "tools", "message": tr("Lo hago."),
                        "steps": [{"tool": s["tool"], "args": s.get("args") or {}} for s in good_steps]}
            self._log_failure("corregido", detail={"logrado_con": request}, request=a["request"],
                              messages=a["messages"], context=a["context"], correcta=correcta)

    def report_failure(self):
        from qgis.PyQt.QtWidgets import QInputDialog
        if not self.agent.messages:
            self._note(tr("Todavía no hay nada que reportar en esta conversación."))
            return
        text, ok = QInputDialog.getMultiLineText(
            self, tr("Reportar fallo"), tr("¿Qué esperabas que hiciera Owen? (opcional, ayuda mucho)"))
        if not ok:
            return
        self._log_failure("reportado", comment=text.strip() or None)
        try:  # lo marcado con 👎 deja de usarse como ejemplo
            self.memory.remove(self.agent.current_request())
        except OSError:
            pass
        self._note(tr("Gracias: guardé este caso para mejorar el modelo (%d en total). "
                   "Puedes exportarlos en «Modelo…».") % len(self.failures))

    def _reject_plan(self):
        self._discard_remaining()
        if self._pending:
            self._log_failure("plan_cancelado", detail={"pasos": [s.to_dict() for s in self._pending]})
        self._turn_steps = []
        self._pending = None
        self._from_diagram = False
        from ..core import diagram
        diagram.LIVE.reject()
        if self._plan_card is not None and not self._plan_card.b_cancel.isHidden():
            self._plan_card.cancel.disconnect()
            self._plan_card._decide(False)
        self._plan_card = None
        self.agent.record_cancelled()
        self._set_busy(False)

    # ---------------------------------------------------------- ejecución
    # Los pasos se ejecutan de uno en uno, devolviendo el control a QGIS entre pasos (y durante los algoritmos
    # de Processing, que corren en segundo plano): la interfaz no se congela, se ve «Paso 3/10…» y el botón
    # ■ detiene el plan.
    def _run_steps(self, steps, resume=None):
        from ..tools import background
        from ..core import diagram
        background.reset_cancel()
        mine, self._from_diagram = getattr(self, "_from_diagram", False), False
        self._exec = {"steps": list(steps), "i": 0, "results": [], "label": "",
                      "offset": resume.done if resume else 0, "resumed": resume is not None or mine,
                      "boxes": diagram.LIVE.take(steps, self._used_layers(steps)),
                      "replaced": [] if mine and self._replace_old else None}
        self._send_icon(True)
        self.btn_send.setToolTip(tr("Detener"))
        background.set_progress_listener(self._on_step_progress)
        QTimer.singleShot(0, self._next_step)

    def _step_label(self, i, n, step):
        from .chat_view import step_title
        title = step_title(step.tool, step.args)
        return (tr("Paso %d/%d: %s") % (i + 1, n, title)) if n > 1 else title

    def _on_step_progress(self, pct, _name):
        ex = self._exec
        if ex is None or not ex["label"]:
            return
        if 0 < pct < 100:
            self.chat.set_thinking_text("%s (%d%%)" % (ex["label"], pct))

    def _next_step(self):
        import time
        from ..tools import background, layout_tools
        from .chat_view import describe_args
        ex = self._exec
        if ex is None:  # nueva conversación mientras tanto
            return
        steps, i, results = ex["steps"], ex["i"], ex["results"]
        stopped = background.cancel_requested()
        if stopped or ex.get("warning") or (results and not results[-1]["ok"]) or i >= len(steps):
            self._finish_steps(stopped)
            return
        step = steps[i]
        if self._remote_turn and not self._remote_turn.allowed(i, step):
            ex["stale"] = True
            self._finish_steps(False)
            return
        ex["label"] = self._step_label(i + ex["offset"], len(steps) + ex["offset"], step)
        self.chat.start_thinking(ex["label"])
        layout_tools.set_preferred(self._work_layout())
        t0 = time.time()
        from ..core.diagram import LIVE
        box, known_box = ex["boxes"][i]
        LIVE.start(box)
        try:
            from ..core import checks
            problem = checks.pre_check(step, self.tools)
            if problem:                 # saldría mal con seguridad: no se ejecuta y el modelo recibe el motivo
                raise ToolError(problem)
            from ..core.result_review import expectation
            from ..core import procedures
            from ..tools import procedure_tools
            if procedures.pending(step.args):
                raise ToolError("Este paso necesita una capa que un paso anterior no produjo.")
            known, used = procedure_tools.snapshot(self.tools, step.args)
            expected = expectation(step, self.tools)
            before = len(self.tools.result_order)
            flow_mark = background.FLOW[-1] if background.FLOW else None
            result = self.tools.registry.execute(step.tool, step.args)
            if self._exec is not ex:
                return
            made, extra = procedure_tools.finish(self.tools, known, step.tool, step.args, used, result)
            procedure_tools.advance(steps, i, made, extra)
            warn = checks.post_check(step, result, self.tools, self.tools.result_order[before:], expected)
            if (self._remote_turn and not warn and step.tool == "buffer_layer"
                    and not self._remote_turn.proposal.bind_result(self.tools, self.tools.result_order[before:], result)):
                ex["stale"] = True
                warn = tr("No pude identificar la capa nueva. Revisa el resultado en QGIS.")
            if warn and isinstance(result, dict):
                ex["warning"] = warn
                if not (result.get("message") or "").endswith(warn):
                    result["message"] = ((result.get("message") or "") + "\n" + warn).strip()
            old = LIVE.done(box, step.args, used, made, extra, procedure_tools.kinds(self.tools, made),
                            background.flow_since(flow_mark), time.time() - t0, warn or "", known_box)
            if ex["replaced"] is not None and made:
                ex["replaced"] += old
            results.append({"tool": step.tool, "ok": True, "result": result})
            self._turn_steps.append(step.to_dict())
            created = result.get("layers") if isinstance(result, dict) else None
            self._turn_created.append((step.tool, step.args, [c for c in (created or []) if isinstance(c, str)]))
            msg = result.get("message") if isinstance(result, dict) else None
            detail = describe_args(step.args, 400) + ("\n" + msg if msg else "")
            self.chat.stop_thinking()
            self.chat.add_step(step.tool, detail, True, time.time() - t0)
            if step.tool == "verify_result" or (isinstance(result, dict) and result.get("verification")):
                self.chat.add_quality(result.get("checks", []), warn)
                ex["quality_shown"] = bool(warn)
            self._owl(react="step")
            self._class_explain(step)
            if isinstance(result, dict) and result.get("image"):
                self.chat.add_image(result["image"])
        except ToolError as exc:
            if self._exec is not ex:
                return
            self._turn_steps.append({"tool": step.tool, "failed": True})
            if not background.cancel_requested():
                self._log_failure("error_herramienta", detail={"tool": step.tool, "args": step.args,
                                                               "error": str(exc)})
            results.append({"tool": step.tool, "ok": False, "error": str(exc)})
            LIVE.fail(box, exc)
            self.chat.stop_thinking()
            self.chat.add_step(step.tool, "%s\n%s" % (describe_args(step.args, 400), exc), False,
                               time.time() - t0)
            self._owl(react="error")
        except Exception as exc:  # noqa: BLE001 - errores inesperados de QGIS
            if self._exec is not ex:
                return
            self._turn_steps.append({"tool": step.tool, "failed": True})
            _log("Fallo en %s: %r" % (step.tool, exc), "Critical")
            results.append({"tool": step.tool, "ok": False, "error": tr("Error interno: %s") % exc})
            LIVE.fail(box, exc)
            self.chat.stop_thinking()
            self.chat.add_step(step.tool, tr("Error interno: %s") % exc, False, time.time() - t0)
            self._owl(react="error")
        finally:
            layout_tools.set_preferred(None)
        if self._exec is ex:
            ex["i"] += 1
            QTimer.singleShot(0, self._next_step)

    # ------------------------------------------------------- modo clase
    def _layer_title(self, ref):
        layer = self.tools.project.mapLayer(ref) if isinstance(ref, str) else None
        return layer.name() if layer is not None else ref

    def _class_explain(self, step):
        """Modo clase: qué hice en este paso y por qué, justo debajo del paso."""
        if not settings.class_mode():
            return
        try:
            from ..core import teach
            from .chat_view import step_title
            text = teach.explain(step.to_dict(), self._layer_title, step_title(step.tool, step.args),
                                 getattr(self, "_reply_lang", None))
            if text:
                self.chat.add_lesson(text)
        except Exception as exc:  # noqa: BLE001 - la explicación nunca debe romper el plan
            _log("Modo clase: %r" % exc, "Warning")

    def _class_guide(self):
        """Al terminar el turno: recuerda los pasos (para «¿cómo lo hago a mano?») y, en modo clase, da la guía."""
        try:
            from ..core import teach
            from .chat_view import step_title
            steps = [s for s in self._turn_steps if isinstance(s, dict) and not s.get("failed")]
            titles = [step_title(s.get("tool"), s.get("args")) for s in steps]
            teach.remember(steps, titles)
            if settings.class_mode() and steps:
                guide = teach.manual(steps, self._layer_title, titles, getattr(self, "_reply_lang", None))
                if guide:
                    self.chat.add_lesson(guide)
        except Exception as exc:  # noqa: BLE001
            _log("Modo clase: %r" % exc, "Warning")

    def _finish_steps(self, stopped):
        from ..tools import background
        ex, self._exec = self._exec, None
        background.set_progress_listener(None)
        offset = ex["offset"]
        done = offset + sum(1 for r in ex["results"] if r["ok"])
        total = offset + len(ex["steps"])
        failure = ex["results"] and not ex["results"][-1]["ok"]
        self.agent.record_results(ex["results"])
        if ex.get("replaced") and not stopped and not failure and not ex.get("warning"):
            self._drop_layers(ex["replaced"])
        if stopped:
            background.reset_cancel()
        if self._remote_turn:
            self._remote_turn.complete(ex, stopped)
            return
        if ex.get("warning") or stopped or (failure and (total > 1 or ex["resumed"])):
            from ..core.resume import checkpoint
            self._turn_steps = []
            self._turn_created = []
            self._set_busy(False)
            if stopped:
                self.agent.record_stopped(done, total)
            else:
                self.agent.record_paused(done, total)
            if ex.get("warning"):
                text = tr("Revisa el resultado del paso %d de %d antes de continuar.") % (done, total)
                text += " " + ex["warning"]
            else:
                text = tr("Pasos completados · %d de %d.") % (done, total)
                if failure and not stopped:
                    text += " " + str(ex["results"][-1].get("error", ""))[:300]
                self._checkpoint = checkpoint(ex, self.tools)
                if self._checkpoint is not None:
                    self.resume_label.setText(tr("Plan en pausa · Próximo paso %d de %d") % (done + 1, total))
                    from ..core import session_pause
                    self.save_pause.setVisible(bool(session_pause.key(self.tools.project)))
                    self.resume_row.show()
                elif done < total:
                    text += " " + tr("Comprueba los cambios y pide un plan nuevo para lo que falta.")
            self.agent.record_answer(text)
            if ex.get("quality_shown"):
                if done < total:
                    self._note(tr("Revisa el resultado del paso %d de %d antes de continuar.") % (done, total))
            else:
                self._note(text, "#c62828" if failure or ex.get("warning") else None)
            return
        if total == 1 and not failure and ex["steps"][0].tool == "verify_result":
            self.agent.record_answer(ex["results"][0]["result"]["message"])
            self._turn_steps = []
            self._turn_created = []
            self._set_busy(False)
            return
        if ex["resumed"]:
            # Un tramo aislado no es un ejemplo completo ni debe provocar otro plan del modelo.
            self._turn_steps = []
            self._turn_created = []
            self._set_busy(False)
            text = tr("Pasos completados · %d de %d.") % (done, total)
            last = ex["results"][-1]
            data = last.get("result")
            if isinstance(data, dict):
                if last["tool"] == "list_layers":
                    names = [str(row.get("name")) for row in data.get("layers", []) if isinstance(row, dict)]
                    text += "\n" + tr("Capas del proyecto (%d)") % len(names)
                    text += "\n" + ", ".join(names[:30])
                elif last["tool"] == "inspect_layer":
                    text += "\n" + " · ".join(str(data[k]) for k in ("name", "type", "crs") if k in data)
                    if "features" in data:
                        text += " · " + tr("%d entidades") % data["features"]
                    fields = [str(f.get("name")) for f in data.get("fields", []) if isinstance(f, dict)]
                    if fields:
                        text += "\n" + ", ".join(fields[:30]) + ("…" if len(fields) > 30 else "")
                elif last["tool"] != "verify_result" and data.get("message"):
                    text += "\n" + str(data["message"])
            self.agent.record_answer(text)
            self._note(text)
            return
        self._ask_model()

    # ------------------------------------------------------------ modos
    def _update_chips(self):
        m = modes.MODES[self.mode]
        from . import icons
        self.mode_chip.setIcon(icons.mode_icon(m["icon"], self._t["accent_text"], 16))
        self.mode_chip.setAccessibleName(m["label"])
        self.flows.setVisible(self.mode == modes.ACCIONES and self.own_layout is None)
        self.mode_chip.setToolTip("%s · %s" % (m["label"], m["card"]))
        r = modes.REASONING[self.reasoning]
        self.reason_chip.setText("%s  ▾" % r["label"])
        self.reason_chip.setToolTip(tr("Razonamiento: %s") % r["tip"])
        self.input.setPlaceholderText(m["placeholder"] if self.layout_target is None
                                      else tr("Pide algo para este layout…"))
        self._fit_toolbar()

    def set_mode(self, key):
        if key not in modes.MODES:
            return
        changed = key != self.mode
        self.mode = key
        self._update_chips()
        if changed and self.agent.messages:
            self._note(tr("Modo %s: %s") % (modes.MODES[key]["label"], modes.MODES[key]["card"]))
        self.input.setFocus()

    def set_reasoning(self, key):
        if key in modes.REASONING:
            self.reasoning = key
            self._update_chips()

    def open_focus(self):
        from .assist_dialogs import FocusDialog
        d = FocusDialog(self.tools.registry, self)
        (getattr(d, "exec", None) or d.exec_)()

    def open_data_hub(self, page="postgres"):
        from .data_hub import DataHub
        dialog = getattr(self, "_data_hub", None)
        if dialog is None:
            dialog = self._data_hub = DataHub(self.tools, self, busy=lambda: self.busy)
        dialog.open_page(page)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def open_qfield(self):
        self.qfield().open()

    def qfield(self):
        from .qfield_dialog import QFieldDialog
        if getattr(self, "_qfield", None) is None:
            self._qfield = QFieldDialog(self)
        return self._qfield

    def open_mobile(self):
        from .mobile_dialog import MobileDialog
        if getattr(self, "_mobile", None) is None:
            self._mobile = MobileDialog(self)
        self._mobile.show()
        self._mobile.raise_()
        self._mobile.activateWindow()

    def open_whatsapp(self):
        from .mobile_dialog import MobileDialog
        if getattr(self, "_whatsapp", None) is None:
            self._whatsapp = MobileDialog(self, whatsapp=True)
        self._whatsapp.show()
        self._whatsapp.raise_()
        self._whatsapp.activateWindow()

    def resume_mobile(self):
        """Al abrir QGIS: vuelve a conectar el teléfono que el usuario pidió recordar."""
        from ..core import phone_link, qfield_link
        if self.own_layout is None and qfield_link.Phones(settings.data_dir()).items:
            self.qfield().resume()
        if self.own_layout is None and getattr(self, "_mobile", None) is None:
            record = phone_link.load(settings.data_dir())
            if record:
                from .mobile_dialog import MobileDialog
                self._mobile = MobileDialog(self)
                self._mobile.resume(record)

    def disconnect_mobile(self, keep=False):
        """`keep`: sólo cambió el proyecto, así que el teléfono recordado sigue conectado."""
        if not keep and getattr(self, "_qfield", None) is not None:
            self._qfield.shutdown()
        if getattr(self, "_whatsapp", None) is not None:
            self._whatsapp.disconnect_bot()
            self._whatsapp.hide()
        if getattr(self, "_mobile", None) is not None:
            if keep and self._mobile.project_changed():
                return
            self._mobile.disconnect_bot()
            self._mobile.hide()

    def open_sites(self):
        if not self.busy:
            from .site_dialog import SiteDialog
            dlg = SiteDialog(self.tools, self, ask=True)
            dlg.exec()
            if dlg.request:
                self._send_text(dlg.request)

    def open_plugins(self):
        from .plugins_dialog import PluginsDialog
        PluginsDialog(self.tools, self).exec()

    def open_sources(self):
        """Ventana sin bloquear el mapa: se puede seleccionar cartas en el índice con ella abierta."""
        from .sources_dialog import SourcesDialog
        d = getattr(self, "_sources_dlg", None)
        try:
            if d is not None and d.isVisible():
                d.raise_()
                d.activateWindow()
                return
        except RuntimeError:        # la ventana ya se destruyó
            pass
        from qgis.utils import iface
        d = SourcesDialog(self.tools, iface.mainWindow())
        d.setModal(False)
        d.show()
        self._sources_dlg = d

    def open_voice(self):
        from .assist_dialogs import VoiceDialog
        d = VoiceDialog(self)
        (getattr(d, "exec", None) or d.exec_)()

    def _suggest_next(self):
        """Después de un geoproceso, botones con lo que suele seguir (como en ArcGIS Pro)."""
        created, self._turn_created = self._turn_created, []
        if self.mode != modes.ACCIONES or not created or self.layout_target is not None:
            return
        from ..core.next_tools import suggest
        options = suggest(created)
        from ..core import i18n
        code = getattr(self, "_reply_lang", None) or i18n.lang()
        options = [i18n.translate_text(o, code) for o in options]
        if options:
            self.chat.add_note(tr("¿Qué sigue?"))
            self.chat.add_options(options)

    # ------------------------------------------------------------ imágenes
    def _ask_vision(self, text, images):
        """Imagen + pregunta: contesta el modelo de visión; si además pide hacer algo, sigue el flujo normal con la
        descripción de la imagen como contexto."""
        from ..core import vision
        if not vision.ready():
            self._note(tr("Para ver imágenes falta el modelo de visión (una sola vez, ~3 GB). Te abro la descarga."))
            self.attachments = list(images) + self.attachments
            import os
            self.attach_label.setText(", ".join(os.path.basename(p) for p in self.attachments))
            self.attach_row.show()
            self.open_vision()
            return
        try:
            context = self.tools.project_context()
        except Exception:  # noqa: BLE001
            context = ""
        from .workers import FuncWorker
        self._generation += 1
        gen = self._generation
        inst = settings.installer()
        import os
        log_dir = os.path.join(settings.data_dir(), "logs")
        from ..core import i18n
        lang = getattr(self, "_reply_lang", None) or i18n.lang()
        worker = FuncWorker(lambda: vision.ask(inst, log_dir, images, text, context, lang, self.who.name), self)
        worker.done.connect(lambda out, g=gen: self._on_vision(g, text, images, out))
        worker.failed.connect(lambda err, g=gen: self._on_vision_failed(g, err))
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        self._set_busy(True, tr("Mirando la imagen"))
        worker.start()

    def _on_vision_failed(self, gen, err):
        if gen != self._generation:
            return
        self._worker = None
        self._set_busy(False)
        self._note(tr("El modelo de visión falló: %s") % err, "#c62828")

    def _on_vision(self, gen, text, images, answer):
        import re
        if gen != self._generation:
            return
        self._worker = None
        self._set_busy(False)
        import os
        names = ", ".join(os.path.basename(p) for p in images)
        self.chat.add_assistant(answer or tr("(el modelo de visión no respondió nada)"))
        self._auto_read(answer or "")
        # la conversación recuerda lo que se vio (para preguntas siguientes)
        self.agent.messages.append({"role": "user", "content": tr("%s\n[Imagen adjunta: %s]") % (text, names)})
        self.agent.record_answer(tr("Lo que se ve en la imagen: %s") % (answer or "")[:2000])
        wants_action = re.search(r"\b(?:pinta|colorea|crea|haz|hazme|aplica|pon|ponle|agrega|a[ñn]ade|carga|"
                                 r"vectoriza|digitaliza|georreferencia|calcula|filtra|selecciona|exporta|replica|"
                                 r"copia el estilo|igual que|como en la imagen)\b", (text or "").lower())
        if wants_action and self.mode == modes.ACCIONES and answer:
            self.agent.start_turn(tr("%s\n(Descripción de la imagen adjunta, hecha por el modelo de visión: %s)")
                                  % (text, answer[:1500]))
            self._turn_steps = []
            self._turn_created = []
            self._ask_model()

    def open_vision(self):
        from .assist_dialogs import VisionDialog
        d = VisionDialog(self)
        (getattr(d, "exec", None) or d.exec_)()

    # ------------------------------------------------------------ código
    def _show_code(self, decision):
        self.chat.stop_thinking()
        if decision.message:
            self.chat.add_narration(decision.message)
        results = []
        for st in decision.steps:
            if st.tool != "run_pyqgis":
                continue
            card = self.chat.add_code(str(st.args.get("code", "")), str(st.args.get("explanation", "")))
            card.run.connect(lambda code, expl, c=card: self._run_code(c, code, expl))
            card.fix.connect(self._fix_code)
            results.append({"tool": "run_pyqgis", "ok": True,
                            "result": {"message": tr("Código entregado al usuario para revisar (aún no se ejecuta).")}})
        self.agent.record_results(results)
        self.agent.record_answer(tr("Te dejé el código para que lo revises; pulsa «Ejecutar» cuando quieras."))
        self._set_busy(False)

    def _run_code(self, card, code, explanation):
        try:
            res = self.tools.registry.execute("run_pyqgis", {"code": code, "explanation": explanation or "script"})
            card.show_result(True, (res or {}).get("output", "") if isinstance(res, dict) else str(res))
        except ToolError as exc:
            card.show_result(False, str(exc))
        except Exception as exc:  # noqa: BLE001
            card.show_result(False, tr("Error interno: %s") % exc)

    def _fix_code(self, error):
        self.mode = modes.CODIGO
        self._update_chips()
        self._send_text(tr("El código falló con este error:\n%s\nCorrígelo.") % error[-1500:])

    # ------------------------------------------------------------ errores
    def ask_about_error(self, text):
        """Abre Owen en modo Errores con el registro de un error (de QGIS o de un paso de Owen)."""
        self.show()
        self.raise_()
        if self.busy:
            self.stop()
        self.mode = modes.ERRORES
        self._update_chips()
        self._send_text(tr("Explícame este error y cómo arreglarlo:\n%s") % (text or "").strip()[-3000:])

    # ------------------------------------------------------------ voz
    def _speak_toggle(self, text):
        from ..core import voice
        if voice.SPEAKER.speaking():
            voice.SPEAKER.stop()
            return
        voice.SPEAKER.speak(text, settings.voice_value("speed", 1.0), settings.voice_value("name", "") or None)

    def _auto_read(self, text):
        if not settings.voice_bool("read", False):
            return
        from ..core import voice
        voice.SPEAKER.speak(text, settings.voice_value("speed", 1.0), settings.voice_value("name", "") or None)
        if settings.voice_bool("flow", False):
            self._flow_timer = QTimer(self)
            self._flow_timer.setInterval(300)

            def check():
                if not voice.SPEAKER.speaking():
                    self._flow_timer.stop()
                    if self._recorder is None and not self.busy:
                        self.toggle_dictation()
            self._flow_timer.timeout.connect(check)
            self._flow_timer.start()

    def toggle_dictation(self):
        from ..core import voice
        if self._recorder is not None:
            self._stop_recording()
            return
        self.btn_mic.setChecked(False)
        if not settings.voice_bool("input", True):
            self._note(tr("El dictado está apagado. Actívalo en Configuración › General › Voz."))
            return
        size = settings.voice_value("size", "base")
        if not voice.dictation_ready() or not voice.model_downloaded(size):
            self._note(tr("Para dictar falta instalar el reconocimiento de voz (una sola vez). Te abro los ajustes de "
                       "voz."))
            self.open_voice()
            return
        voice.SPEAKER.stop()
        from .voice_task import Signals
        self._sig = Signals()
        self._sig.pause.connect(lambda: self._stop_recording(auto=True))
        auto = settings.voice_bool("autosubmit", True)
        pause = float(settings.voice_value("pause", 1.6)) if auto else None
        try:
            rec = voice.Recorder(pause=pause, on_pause=self._sig.pause.emit)
            rec.start()
        except Exception as exc:  # noqa: BLE001 - sin micrófono, permisos…
            self._note(tr("No pude usar el micrófono: %s") % exc, "#c62828")
            return
        self._recorder = rec
        self._owl("listen")
        self.btn_mic.setChecked(True)
        self._placeholder = self.input.placeholderText()
        self.input.setPlaceholderText(tr("Escuchando… (Enter o el micrófono para terminar)"))
        self.input.setFocus()

    def _stop_recording(self, auto=False):
        if self._recorder is None:
            return
        rec, self._recorder = self._recorder, None
        self._owl("idle")
        audio = rec.stop()
        self.btn_mic.setChecked(False)
        self.input.setPlaceholderText(getattr(self, "_placeholder", "") or modes.MODES[self.mode]["placeholder"])
        from .voice_task import TranscribeWorker
        self.chat.start_thinking(tr("Transcribiendo"))
        worker = TranscribeWorker(audio, settings.voice_value("size", "base"), self)
        generation = self._generation
        worker.done.connect(lambda text: self._on_transcribed(text) if generation == self._generation else None)
        worker.failed.connect(lambda err: generation == self._generation and (self.chat.stop_thinking(),
                                           self._note("No pude transcribir: %s" % err, "#c62828")))
        worker.finished.connect(worker.deleteLater)
        self._voice_worker = worker
        worker.start()

    def _on_transcribed(self, text):
        self.chat.stop_thinking()
        self._voice_worker = None
        text = (text or "").strip()
        if not text:
            self._note(tr("No se escuchó nada. Revisa el micrófono e inténtalo otra vez."))
            return
        current = self.input.toPlainText().strip()
        self.input.setPlainText((current + " " + text).strip())
        if settings.voice_bool("autosubmit", True):
            self._on_send_clicked()
        else:
            self.input.setFocus()

    def _escape(self):
        """Esc: detiene lo que Owen está haciendo; si hay un plan esperando, lo cancela."""
        if self.stop():
            return
        if self._pending is not None:
            self._reject_plan()

    def _undo_shortcut(self):
        """Ctrl+Z con la caja vacía: deshace el último cambio de Owen (como escribir «deshaz»)."""
        if self.busy:
            return
        self._send_text(tr("Deshaz el último cambio"))

    def _layer_names(self):
        from qgis.core import QgsProject
        from ..tools.qgis_tools import own_layers
        return [lyr.name() for lyr in own_layers()]

    def stop(self):
        """Botón ■: detiene el modelo o el plan en curso."""
        from ..tools import background
        if self._remote_turn:
            self._remote_turn.cancel()
            return True
        if self._exec is not None:
            background.cancel_current()
            self.chat.set_thinking_text(tr("Deteniendo…"))
            return True
        if self._worker is not None:
            self._generation += 1
            self._worker = None
            self._note("Detenido.")
            self._set_busy(False)
            return True
        return False
