"""Ventana de primer uso y configuración: instala todo con un clic, sin claves ni programas aparte."""

import html

from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtWidgets import (QFrame, 
    QApplication,
    QButtonGroup,
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..core import settings
from ..installer.system import free_disk_gb, recommend_model, total_ram_gb
from .workers import InstallWorker, SelfTestWorker
from ..core.i18n import tr


def _yes():
    value = getattr(QMessageBox, "Yes", None)
    return value if value is not None else QMessageBox.StandardButton.Yes


def _checked():
    return Qt.CheckState.Checked if hasattr(Qt, "CheckState") else Qt.Checked


def _unchecked():
    return Qt.CheckState.Unchecked if hasattr(Qt, "CheckState") else Qt.Unchecked


_AI_STATE = {}   # descarga de modelos de IA en curso (vive aunque se cierre la ventana)


def start_ai_download(keys, with_runtime=True):
    """Lanza en segundo plano la instalación de las bibliotecas que falten y la descarga de `keys`."""
    from qgis.core import Qgis, QgsApplication
    from qgis.utils import iface
    from ..core import geoai_models as gm
    if _AI_STATE.get("task") is not None and not _AI_STATE.get("done"):
        return _AI_STATE["task"]

    def done(ok, report, failed):
        _AI_STATE["done"] = True
        _AI_STATE["refresh"] = True
        msg = (tr("Modelos de IA listos: %s.") % ", ".join(report)) if report else tr("No se descargó nada.")
        if failed:
            msg += tr(" Fallaron: %s.") % "; ".join(failed)
        if not ok:
            msg = tr("Descarga de modelos de IA detenida. ") + ((tr("Ya quedaron: %s.") % ", ".join(report)) if report else "")
        try:
            level = Qgis.MessageLevel.Warning if failed or not ok else Qgis.MessageLevel.Success
        except AttributeError:
            level = Qgis.Warning if failed or not ok else Qgis.Success
        if iface is not None:
            iface.messageBar().pushMessage("Owen", msg, level, 12)

    task = gm.make_task(list(keys), with_runtime, done)
    _AI_STATE.update({"task": task, "done": False, "refresh": False})
    QgsApplication.taskManager().addTask(task)
    return task



def _user_role():
    return Qt.ItemDataRole.UserRole if hasattr(Qt, "ItemDataRole") else Qt.UserRole


def _version():
    """Versión leída del metadata.txt instalado (QGIS guarda en caché la de cuando arrancó)."""
    import os
    import re
    try:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "metadata.txt")
        with open(path, encoding="utf-8") as fh:
            m = re.search(r"^version=(.+)$", fh.read(), re.M)
        return tr("Versión %s") % m.group(1).strip() if m else ""
    except Exception:  # noqa: BLE001
        return ""


def _cursor():
    from qgis.PyQt.QtCore import Qt
    from qgis.PyQt.QtGui import QCursor
    shape = getattr(Qt, "PointingHandCursor", None)
    if shape is None:
        shape = Qt.CursorShape.PointingHandCursor
    return QCursor(shape)


def _wait_cursor():
    from qgis.PyQt.QtCore import Qt
    from qgis.PyQt.QtGui import QCursor
    shape = getattr(Qt, "WaitCursor", None)
    if shape is None:
        shape = Qt.CursorShape.WaitCursor
    return QCursor(shape)

class SetupDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Owen — modelo y configuración"))
        self.setMinimumWidth(560)
        from . import theme
        self._t = theme.tokens(self)
        theme.dress(self, self._t, "OwenSettingsDialog")
        self.installer = settings.installer()
        self.ram = total_ram_gb()
        self._worker = None
        self.manual_after = None
        self._build_ui()
        self._load()

    # ------------------------------------------------------------------ UI
    PAGE_ICONS = {"general": "gear", "modelo": "chip", "memoria": "bookmark", "privacidad": "shield",
                  "geoia": "sparkle", "mejorar": "chart", "fuentes": "globe", "atajos": "keyboard",
                  "aprender": "book", "manual": "manual", "acerca": "help"}

    def _page(self, key, title, subtitle=""):
        """Una sección del menú lateral: devuelve el layout donde van sus controles."""
        from qgis.PyQt.QtWidgets import QListWidgetItem, QScrollArea
        scroll = QScrollArea()          # en pantallas bajas (laptops) la sección se desplaza
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(getattr(QFrame, "NoFrame", None) or QFrame.Shape.NoFrame)
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(24, 20, 24, 16)
        lay.setSpacing(12)
        words = QVBoxLayout()
        words.setSpacing(2)
        head = QLabel(title)
        head.setStyleSheet("font-size: 18px; font-weight: 600;")
        words.addWidget(head)
        lay.addLayout(words)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setWordWrap(True)
            sub.setStyleSheet("color: %s; font-size: 12px;" % self._t["text_secondary"])
            words.addWidget(sub)
        scroll.setWidget(content)
        self.pages.addWidget(scroll)
        item = QListWidgetItem(title)
        item.setData(_user_role(), key)
        from . import icons
        item.setIcon(getattr(icons, self.PAGE_ICONS.get(key, "help") + "_icon")(self._t["text_secondary"], 17))
        self.nav.addItem(item)
        self._page_layouts[key] = lay
        return lay

    def _row_button(self, icon_maker, title, hint, slot):
        """Fila de configuración tipo tarjeta: icono, título con su explicación y una flecha «›» a la derecha."""
        from qgis.PyQt.QtCore import Qt as _Qt
        from . import icons, theme
        b = QPushButton()
        theme.set_class(b, "row")
        b.setAccessibleName(title)
        b.setCursor(_cursor())
        row = QHBoxLayout(b)
        row.setContentsMargins(14, 4, 12, 4)
        row.setSpacing(12)
        ic = QLabel()
        ic.setPixmap(icon_maker(self._t["text_secondary"], 18).pixmap(18, 18))
        row.addWidget(ic)
        words = QLabel("<span style='color:%s; font-size:13px; font-weight:600'>%s</span><br>"
                       "<span style='color:%s; font-size:11px'>%s</span>" % (
            self._t["text_primary"], html.escape(title), self._t["text_secondary"], html.escape(hint)))
        row.addWidget(words, 1)
        chev = QLabel()
        chev.setPixmap(icons.chevron_right_icon(self._t["text_secondary"], 16).pixmap(16, 16))
        row.addWidget(chev)
        for w in (ic, words, chev):
            w.setAttribute(_Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            w.setStyleSheet("background: transparent;")
        b.clicked.connect(slot)
        return b

    def show_page(self, key):
        for i in range(self.nav.count()):
            if self.nav.item(i).data(_user_role()) == key:
                self.nav.setCurrentRow(i)
                return

    def _build_ui(self):
        from qgis.PyQt.QtWidgets import QListWidget, QStackedWidget
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        body = QHBoxLayout()
        body.setSpacing(0)
        side = QWidget()
        side.setObjectName("owenSide")
        side.setStyleSheet("#owenSide { background-color: %s; border-right: 1px solid %s; }" % (
            self._t["bg_side"], self._t["border_subtle"]))
        sv = QVBoxLayout(side)
        sv.setContentsMargins(12, 16, 12, 12)
        top = QHBoxLayout()
        from .mascot import OwlMascot
        owl = OwlMascot(34, lively=settings.mascot_enabled())
        top.addWidget(owl)
        top.addWidget(QLabel("<span style='font-size:15px'><b>Owen</b></span><br>"
                             "<span style='color:%s; font-size:11px'>%s</span>" % (self._t["text_secondary"],
                                                                                    html.escape(_version()))))
        top.addStretch(1)
        sv.addLayout(top)
        sv.addSpacing(8)
        self.nav = QListWidget()
        from . import theme as _theme
        from .widgets import OptionCard, style_nav
        style_nav(self.nav, self._t, 40)
        self.nav.setIconSize(QSize(17, 17))
        self.nav.setFixedWidth(200)
        sv.addWidget(self.nav, 1)
        free_note = QLabel(tr("Gratis, local y de código abierto"))
        free_note.setWordWrap(True)
        free_note.setStyleSheet("color: %s; font-size: 11px;" % self._t["text_secondary"])
        sv.addWidget(free_note)
        body.addWidget(side)
        self.pages = QStackedWidget()
        body.addWidget(self.pages, 1)
        outer.addLayout(body, 1)
        self._page_layouts = {}
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)

        gen = self._page("general", tr("General"), tr("Idioma y comportamiento de Owen."))
        lay = self._page("modelo", tr("Modelo"), tr("El cerebro de Owen. Es un modelo abierto (Qwen3 1.7B afinado "
                                                     "para QGIS) que corre en tu computadora."))
        intro = QLabel(tr("Owen funciona <b>en tu computadora</b>: sin claves de API, sin cuentas y sin "
                       "programas aparte. Sólo la primera instalación descarga el motor y el modelo; "
                       "después funciona sin Internet y tus datos no salen del equipo."))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        free = free_disk_gb(settings.data_dir())
        self.lbl_pc = QLabel(tr("Tu equipo: %s de RAM · %s libres en disco") % (
            tr("%.0f GB") % self.ram if self.ram else tr("RAM desconocida"),
            tr("%.1f GB") % free if free is not None else "?"))
        lay.addWidget(self.lbl_pc)

        self._build_assistants(lay)
        if len(self.assistants) > 1:
            lay.itemAt(0).layout().itemAt(1).widget().setText(
                tr("Son modelos abiertos, afinados para QGIS, que corren en tu computadora."))
        self.mode_group = QButtonGroup(self)
        # --- local integrado
        box = QFrame()
        _theme.set_class(box, "card")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(14, 12, 14, 12)
        self.rb_local = QRadioButton(tr("Asistente local integrado (recomendado)"))
        bl.addWidget(self.rb_local)
        self.local_panel = QWidget()
        fl = QFormLayout(self.local_panel)
        self.cb_model = QComboBox()
        self.cb_model.currentIndexChanged.connect(self._refresh_local)
        fl.addRow(tr("Modelo:"), self.cb_model)
        self.lbl_desc = QLabel()
        self.lbl_desc.setWordWrap(True)
        fl.addRow(self.lbl_desc)
        self.lbl_state = QLabel()
        self.lbl_state.setWordWrap(True)
        fl.addRow(self.lbl_state)
        self.progress = QProgressBar()
        self.progress.hide()
        fl.addRow(self.progress)
        row = QHBoxLayout()
        self.b_install = QPushButton(tr("Instalar"))
        _theme.set_class(self.b_install, "primary")
        self.b_install.clicked.connect(self.install)
        self.b_cancel = QPushButton(tr("Cancelar"))
        self.b_cancel.clicked.connect(self.cancel_install)
        self.b_cancel.hide()
        self.b_import = QPushButton(tr("Desde archivo…"))
        self.b_import.setToolTip(tr("Usar un modelo .gguf que ya tienes (p. ej. el que entrenaste en Colab). "
                                 "Se agrega a la lista sin copiarlo ni reemplazar a los demás."))
        self.b_import.clicked.connect(self.import_file)
        self.b_delete = QPushButton(tr("Eliminar modelo"))
        self.b_delete.clicked.connect(self.delete_model)
        self.b_catalog = QPushButton(tr("Buscar modelos nuevos"))
        self.b_catalog.setToolTip(tr("Descarga la lista actualizada de modelos (no instala nada)."))
        self.b_catalog.clicked.connect(self.update_catalog)
        for b in (self.b_install, self.b_cancel, self.b_import, self.b_delete):
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(self.b_catalog)
        fl.addRow(row)
        bl.addWidget(self.local_panel)
        lay.addWidget(box)

        # --- sólo reglas
        self.rb_rules = QRadioButton(tr("Sólo reglas (0 MB)"))
        rules = QFrame()
        _theme.set_class(rules, "card")
        rl = QVBoxLayout(rules)
        rl.setContentsMargins(14, 12, 14, 12)
        rl.setSpacing(4)
        rl.addWidget(self.rb_rules)
        rules_hint = QLabel(tr("Órdenes comunes como «pinta México de verde», «oculta la capa ríos» o «buffer de "
                               "500 m a escuelas»."))
        rules_hint.setWordWrap(True)
        rules_hint.setStyleSheet(_theme.muted(self._t, 11) + " padding-left: 24px;")
        rl.addWidget(rules_hint)
        lay.addWidget(rules)

        # --- ollama (avanzado)
        self.rb_ollama = QRadioButton(tr("Avanzado: usar un Ollama que ya tengas instalado"))
        lay.addWidget(self.rb_ollama)
        self.ollama_panel = QWidget()
        fo = QFormLayout(self.ollama_panel)
        self.ed_url = QLineEdit()
        self.ed_omodel = QLineEdit()
        fo.addRow(tr("Dirección:"), self.ed_url)
        fo.addRow(tr("Modelo:"), self.ed_omodel)
        lay.addWidget(self.ollama_panel)

        for rb in (self.rb_local, self.rb_rules, self.rb_ollama):
            self.mode_group.addButton(rb)
            rb.toggled.connect(self._mode_changed)
        if settings.OFFICIAL_ONLY:
            # Por ahora sólo el modelo entrenado de Owen: sin elegir otros, sin «Desde archivo…» ni Ollama.
            self.cb_model.setEnabled(False)
            for w in (self.b_import, self.b_delete, self.rb_ollama, self.ollama_panel):
                w.hide()
            self.b_catalog.setText(tr("Buscar actualización"))
            self._voice_labels()

        # --- general
        lv = gen
        from ..core import i18n
        self.cb_lang = QComboBox()
        self.cb_lang.addItem(tr("Automático (idioma de QGIS: %s)") % i18n.NAMES.get(i18n.qgis_lang(), "English"),
                             "auto")
        for code in i18n.LANGS:
            self.cb_lang.addItem(i18n.NAMES[code], code)
        card = OptionCard(self._t)
        card.add(tr("Idioma de los menús"), tr("Cambia al reiniciar QGIS · En el chat responde en tu idioma"),
                 self.cb_lang)
        lv.addWidget(card)
        card = OptionCard(self._t)
        self.chk_mascot = (card.switch(tr("Búho animado"), tr("Sigue el cursor y reacciona al estado de Owen"))
                           if len(self.assistants) < 2 else
                           card.switch(tr("Logo animado"), tr("Se mueve y reacciona a lo que pasa en el chat")))
        self.chk_prewarm = card.switch(tr("Precargar modelo al iniciar QGIS"),
                                       tr("Responde más rápido · ~2 GB de RAM"))
        self.chk_glide = card.switch(tr("Zoom suave del mapa"), tr("Transición fluida al acercar o alejar"))
        self.chk_maps = card.switch(tr("Varios mapas con pestañas"),
                                    tr("Cada mapa del proyecto con sus propias capas; los layouts también en pestañas"))
        self.chk_symbology = card.switch(tr("Simbología avanzada"),
                                         tr("Panel de estilos al modo de ArcGIS Pro · Su botón está arriba de las capas"))
        self.chk_class = card.switch(tr("Modo clase"),
                                     tr("Explica cada paso e incluye instrucciones manuales en QGIS"))
        lv.addWidget(card)
        from . import icons
        lv.addWidget(self._row_button(icons.wave_icon, tr("Voz (leer y dictar)"),
                                      tr("Leer las respuestas en voz alta y dictar con el micrófono"),
                                      lambda: self._sub_dialog("VoiceDialog")))
        lv.addWidget(self._row_button(icons.eye_icon, tr("Modelo de visión (imágenes)"),
                                      tr("Para que Owen entienda capturas, fotos y mapas que le pegues"),
                                      lambda: self._sub_dialog("VisionDialog")))
        lv.addStretch(1)

        # --- memoria
        lv = self._page("memoria", tr("Memoria"), tr("Lo que Owen recuerda entre conversaciones. Todo se guarda "
                                                      "sólo en esta computadora."))
        self._scope = settings.memory()
        card = OptionCard(self._t)
        self.chk_learn = card.switch(
            tr("Aprender por separado en cada proyecto"),
            tr("Los ejemplos se guardan en este perfil, separados por archivo de proyecto.")
            if self._scope.key else tr("La memoria de este proyecto es temporal."))
        lv.addWidget(card)
        ll = QHBoxLayout()
        self.b_forget = QPushButton()
        _theme.set_class(self.b_forget, "secondary")
        self.b_forget.clicked.connect(self.clear_memory)
        ll.addWidget(self.b_forget)
        ll.addStretch(1)
        lv.addLayout(ll)
        lv.addWidget(QLabel(tr("Preferencia de este proyecto")))
        self.project_note = QLineEdit(self._scope.note)
        self.project_note.setMaxLength(350)
        self.project_note.setPlaceholderText(tr("Ejemplo · Áreas en hectáreas, mapas en A3"))
        lv.addWidget(self.project_note)
        self._build_notes(lv)
        lv.addStretch(1)

        # --- privacidad
        lv = self._page("privacidad", tr("Privacidad"), tr("Owen funciona en tu equipo: tus capas, archivos y "
                                                            "peticiones no salen de él."))
        from ..core import share
        note = tr("Se envían las peticiones que fallaron o que salieron bien después de reintentar: la conversación, "
                  "los nombres de capas y campos del proyecto y el error. No se envían tus datos, tus archivos ni sus "
                  "rutas (solo el nombre del archivo), ni correos. Llegan al Google Drive del autor.")
        card = OptionCard(self._t)
        self.chk_share = card.switch(tr("Compartir mis fallos con el autor de Owen para mejorarlo") + (
            "" if share.available() else tr(" (no disponible en esta versión)")), note)
        self.chk_share.setEnabled(share.available())
        lv.addWidget(card)
        sh = QHBoxLayout()
        b_test = QPushButton(tr("Probar envío"))
        b_test.setToolTip(tr("Envía un reporte de prueba (sin datos de tu proyecto) para comprobar la conexión."))
        b_test.setEnabled(share.available())
        b_test.clicked.connect(self._test_share)
        _theme.set_class(b_test, "secondary")
        sh.addWidget(b_test)
        sh.addStretch(1)
        lv.addLayout(sh)
        import os
        from qgis.PyQt.QtCore import QUrl
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        legal = QLabel(tr('Owen funciona en tu equipo; solo envía fallos si activas la casilla de arriba. '
                       '<a href="%s">Aviso de privacidad</a> · '
                       '<a href="%s">Licencia GPL v2+</a>') % (
                           QUrl.fromLocalFile(os.path.join(base, "PRIVACIDAD.md")).toString(),
                           QUrl.fromLocalFile(os.path.join(base, "LICENSE")).toString()))
        legal.setObjectName("legalLabel")
        legal.setOpenExternalLinks(True)
        _theme.link_color(legal, self._t)
        legal.setWordWrap(True)
        lv.addWidget(legal)
        lv.addStretch(1)

        # --- modelos de IA geoespacial (ONNX)
        av = self._page("geoia", tr("IA geoespacial"), tr("Modelos de IA geoespacial (opcional)"))
        ai_info = QLabel(tr("Modelos preentrenados para detectar árboles, autos, aviones, barcos o tanques y segmentar "
                         "edificios, caminos o cobertura. Se guardan en tu equipo y no se borran al actualizar "
                         "Owen; puedes respaldarlos en un .zip."))
        ai_info.setWordWrap(True)
        av.addWidget(ai_info)
        from qgis.PyQt.QtWidgets import QListWidget
        self.lst_ai = QListWidget()
        self.lst_ai.setMinimumHeight(280)
        self.lst_ai.setWordWrap(True)
        self.lst_ai.setHorizontalScrollBarPolicy(getattr(Qt, "ScrollBarPolicy", Qt).ScrollBarAlwaysOff)
        av.addWidget(self.lst_ai)
        self.lbl_ai = QLabel()
        self.lbl_ai.setWordWrap(True)
        av.addWidget(self.lbl_ai)
        self.pb_ai = QProgressBar()
        self.pb_ai.hide()
        av.addWidget(self.pb_ai)
        row_ai = QHBoxLayout()
        self.b_ai_get = QPushButton(tr("Descargar seleccionados"))
        self.b_ai_get.setToolTip(tr("Instala las bibliotecas que falten (onnxruntime, pymupdf, rapidocr) y descarga los modelos marcados en segundo plano "
                                 "(puedes cerrar esta ventana)."))
        self.b_ai_get.clicked.connect(self.download_ai)
        self.b_ai_stop = QPushButton(tr("Detener"))
        self.b_ai_stop.clicked.connect(self.stop_ai)
        self.b_ai_stop.hide()
        b_ai_backup = QPushButton(tr("Respaldar…"))
        b_ai_backup.setToolTip(tr("Guarda una copia de todos los modelos descargados en un .zip."))
        b_ai_backup.clicked.connect(self.backup_ai)
        b_ai_import = QPushButton(tr("Importar…"))
        b_ai_import.setToolTip(tr("Agrega modelos desde un respaldo .zip o desde archivos .onnx."))
        b_ai_import.clicked.connect(self.import_ai)
        for b in (self.b_ai_get, self.b_ai_stop, b_ai_backup, b_ai_import):
            row_ai.addWidget(b)
        row_ai.addStretch(1)
        av.addLayout(row_ai)
        av.addStretch(1)
        from qgis.PyQt.QtCore import QTimer
        self._ai_timer = QTimer(self)
        self._ai_timer.setInterval(500)
        self._ai_timer.timeout.connect(self._ai_poll)
        self._ai_timer.start()

        iv = self._page("mejorar", tr("Mejorar el modelo"), tr("Pon a prueba el modelo y revisa sus fallos para "
                                                                "entrenar la siguiente versión."))
        self.lbl_fail = QLabel()
        self.lbl_fail.setWordWrap(True)
        iv.addWidget(self.lbl_fail)
        row3 = QHBoxLayout()
        self.b_selftest = QPushButton(tr("Autoexamen"))
        self.b_selftest.setToolTip(tr("El modelo resuelve ~42 tareas de prueba sin tocar tu proyecto (10–30 min)"))
        self.b_selftest.clicked.connect(self.run_selftest)
        b_export = QPushButton(tr("Exportar fallos…"))
        b_export.clicked.connect(self.export_failures)
        b_clear = QPushButton(tr("Borrar fallos"))
        b_clear.clicked.connect(self.clear_failures)
        self.b_battery = QPushButton(tr("Batería real"))
        self.b_battery.setToolTip(tr("Owen ejecuta ~20 peticiones típicas en tu QGIS con tus datos descargados y "
                                     "dice qué falló; al final quita lo que agregó (1–2 min)"))
        self.b_battery.clicked.connect(self.run_battery)
        for b in (self.b_selftest, self.b_battery, b_export, b_clear):
            row3.addWidget(b)
        row3.addStretch(1)
        iv.addLayout(row3)
        iv.addStretch(1)
        lay.addStretch(1)
        self._build_sources(self._page("fuentes", tr("Fuentes de datos"),
                                       tr("Información oficial que Owen descarga a tu computadora: INEGI, SMN y SGM.")))
        self._build_shortcuts(self._page("atajos", tr("Atajos de teclado"),
                                         tr("Todo lo que puedes hacer en el panel sin soltar el teclado.")))
        self._build_learn(self._page("aprender", tr("Aprender"), tr("Ideas de lo que puedes pedirle a Owen. "
                                                                     "Haz clic en una para copiarla.")))
        self._build_manual(self._page("manual", tr("Manual"), tr("Todo lo que hace Owen, explicado paso a paso. Pulsa una "
                                                                 "petición en verde para pasarla al chat.")))
        self._build_about(self._page("acerca", tr("Acerca de")))

        btns = QHBoxLayout()
        btns.setContentsMargins(16, 10, 16, 10)
        btns.setSpacing(8)
        btns.addStretch(1)
        b_save = QPushButton(tr("Guardar"))
        _theme.set_class(b_save, "primary")
        b_save.setDefault(True)
        b_save.clicked.connect(self.save)
        b_close = QPushButton(tr("Cerrar"))
        b_close.clicked.connect(self.reject)
        btns.addWidget(b_close)
        btns.addWidget(b_save)
        line = QFrame()
        _theme.set_class(line, "divider")
        outer.addWidget(line)
        outer.addLayout(btns)
        self.nav.setCurrentRow(0 if settings.first_run_done() else 1)
        wide = max(self.pages.widget(i).widget().minimumSizeHint().width() for i in range(self.pages.count()))
        self.setMinimumWidth(self.nav.width() + 24 + wide + 16)
        self.resize(880, 640)

    def _sub_dialog(self, name):
        from . import assist_dialogs
        d = getattr(assist_dialogs, name)(self)
        (getattr(d, "exec", None) or d.exec_)()

    # ------------------------------------------------------------------ secciones nuevas
    def _build_sources(self, lv):
        from qgis.PyQt.QtCore import Qt as _Qt
        from .logo_tile import logo_card, screen_ratio
        marks = QHBoxLayout()
        marks.setSpacing(10)
        for key in ("inegi", "smn", "sgm", "conabio", "ssn", "cenapred"):
            pix = logo_card(key, 66, 48, screen_ratio(self), radius=9)
            if pix is not None:
                tile = QLabel()
                tile.setPixmap(pix)
                tile.setFixedSize(66, 48)
                tile.setAlignment(_Qt.AlignmentFlag.AlignCenter)
                marks.addWidget(tile)
        marks.addStretch(1)
        lv.addLayout(marks)
        lv.addSpacing(6)
        self.lbl_downloads = QLabel()
        self.lbl_downloads.setWordWrap(True)
        lv.addWidget(self.lbl_downloads)
        row = QHBoxLayout()
        b_change = QPushButton(tr("Cambiar carpeta…"))
        b_change.clicked.connect(self._change_downloads)
        row.addWidget(b_change)
        b_open = QPushButton(tr("Abrir Fuentes de datos…"))
        b_open.clicked.connect(self._open_sources)
        row.addWidget(b_open)
        row.addStretch(1)
        lv.addLayout(row)
        info = QLabel(tr("INEGI: cartas topográficas 1:50 000 en SHP (la edición más reciente). Cada carta llega "
                         "descomprimida a una carpeta con su clave. En el chat: «descarga las cartas H13A11 y "
                         "G14C15» y después «agrega las curvas de nivel de todas las cartas».\n"
                         "SMN-CONAGUA: estaciones climatológicas y sus datos («descarga los datos de la estación "
                         "28001»), climogramas y mapas de climas.\n"
                         "SGM: cartas geológico-mineras en PDF, ya vectorizadas («descarga la carta geológica "
                         "G14-A61»)."))
        info.setWordWrap(True)
        info.setStyleSheet("color: %s;" % self._t["text_secondary"])
        lv.addWidget(info)
        lv.addStretch(1)
        self._show_downloads()

    def _show_downloads(self):
        import os
        path = os.path.normpath(settings.download_dir()) if settings.download_dir() else ""
        self.lbl_downloads.setText(tr("Carpeta de descargas: <b>%s</b>") % html.escape(path) if path else
                                   tr("Carpeta de descargas: te preguntaré la primera vez (por omisión, Descargas)."))

    def _change_downloads(self):
        from ..tools.source_tools import ask_download_dir
        ask_download_dir(self, force=True)
        self._show_downloads()

    def _open_sources(self):
        from .sources_dialog import SourcesDialog
        d = SourcesDialog(None, self)
        (getattr(d, "exec", None) or d.exec_)()
        self._show_downloads()

    def _build_notes(self, lv):
        """Notas fijas que Owen toma en cuenta en cada petición («trabajo en EPSG:6372»)."""
        from qgis.PyQt.QtWidgets import QListWidget
        box = QGroupBox(tr("Notas para todos los proyectos"))
        nv = QVBoxLayout(box)
        info = QLabel(tr("Reglas tuyas que Owen respeta siempre. También puedes decírselo en el chat: "
                         "«recuerda que trabajo en EPSG:6372»."))
        info.setWordWrap(True)
        info.setStyleSheet("color: %s;" % self._t["text_secondary"])
        nv.addWidget(info)
        self.lst_notes = QListWidget()
        self.lst_notes.setMinimumHeight(96)
        self.lst_notes.setMaximumHeight(170)
        nv.addWidget(self.lst_notes)
        row = QHBoxLayout()
        self.ed_note = QLineEdit()
        self.ed_note.setPlaceholderText(tr("p. ej. Trabajo en EPSG:6372 (ITRF2008 / LCC)"))
        self.ed_note.returnPressed.connect(self._add_note)
        row.addWidget(self.ed_note, 1)
        b_add = QPushButton(tr("Agregar"))
        b_add.clicked.connect(self._add_note)
        row.addWidget(b_add)
        b_del = QPushButton(tr("Borrar la seleccionada"))
        b_del.clicked.connect(self._del_note)
        row.addWidget(b_del)
        nv.addLayout(row)
        lv.addWidget(box)
        self._fill_notes()

    def _fill_notes(self):
        self.lst_notes.clear()
        for note in settings.notes():
            self.lst_notes.addItem(note)

    def _add_note(self):
        text = self.ed_note.text().strip()
        if text:
            settings.add_note(text)
            self.ed_note.clear()
            self._fill_notes()

    def _del_note(self):
        row = self.lst_notes.currentRow()
        if row < 0:
            return
        if QMessageBox.question(self, "Owen", tr("¿Borrar esta nota? Owen dejará de tomarla en cuenta.")) != _yes():
            return
        settings.remove_note(row)
        self._fill_notes()

    def _build_shortcuts(self, lv):
        from .shortcuts import SHORTCUTS
        from qgis.PyQt.QtWidgets import QGridLayout
        for group, rows in SHORTCUTS:
            box = QGroupBox(tr(group))
            grid = QGridLayout(box)
            grid.setColumnStretch(1, 1)
            for i, (keys, what, note) in enumerate(rows):
                k = QLabel(" + ".join("<span style='background: %s'>&nbsp;%s&nbsp;</span>"
                                      % (self._t["border_subtle"], html.escape(tr(x))) for x in keys.split("+")))
                k.setMinimumWidth(190)
                grid.addWidget(k, i, 0)
                d = QLabel(tr(what) + ("<br><span style='color:%s; font-size:11px'>%s</span>" % (self._t["text_secondary"], tr(note))
                                       if note else ""))
                d.setWordWrap(True)
                grid.addWidget(d, i, 1)
            lv.addWidget(box)
        lv.addStretch(1)

    def _practice(self):
        from .practice_progress import Practice
        dialog = Practice(self)
        try:
            (getattr(dialog, "exec", None) or dialog.exec_)()
        finally:
            dialog.deleteLater()

    def _build_learn(self, lv):
        self.practice = QPushButton(tr("Práctica personalizada"))
        self.practice.clicked.connect(self._practice)
        lv.addWidget(self.practice)
        from . import theme
        from .shortcuts import EXAMPLES
        for group, phrases in EXAMPLES:
            box = QGroupBox(tr(group))
            bv = QVBoxLayout(box)
            for ph in phrases:
                b = QPushButton(tr(ph))
                theme.set_class(b, "example")
                b.setToolTip(tr("Copiar al portapapeles"))
                b.clicked.connect(lambda _=False, t=tr(ph): self._copy(t))
                bv.addWidget(b)
            lv.addWidget(box)
        guide = QLabel(tr('Paso a paso y con ejemplos: <a href="manual">Manual de Owen</a>'))
        guide.linkActivated.connect(lambda _l: self.show_page("manual"))
        theme.link_color(guide, self._t)
        lv.addWidget(guide)
        lv.addStretch(1)

    def _build_manual(self, lv):
        from .manual_view import ManualView
        self.manual = ManualView(self._t, self._manual_window)
        self.manual.note_text = tr("Pasé la petición al chat. Cierra Configuración para revisarla y enviarla.")
        lv.addWidget(self.manual, 1)

    def _manual_window(self):
        """El manual en su ventana. Configuración no deja usar el resto de QGIS, así que primero se cierra."""
        if self._worker:
            self.manual.say(tr("Espera a que termine la descarga del modelo para cerrar Configuración."))
            return
        self.manual_after = self.manual.current or ""
        self.reject()

    def _copy(self, text):
        QApplication.clipboard().setText(text)
        try:
            from qgis.utils import iface
            iface.messageBar().pushInfo("Owen", tr("Copiado: pégalo en el chat de Owen."))
        except Exception:  # noqa: BLE001
            pass

    def _build_about(self, lv):
        from . import theme
        from .mascot import OwlMascot
        owl = OwlMascot(96, lively=settings.mascot_enabled())
        lv.addWidget(owl, 0, Qt.AlignmentFlag.AlignHCenter if hasattr(Qt, "AlignmentFlag") else Qt.AlignHCenter)
        text = QLabel(tr(
            "<p><b>Owen</b> · %s</p>"
            "<p>Asistente de IA para QGIS, <b>gratuito, local y de código abierto</b>: el complemento es software "
            "libre (GPL v2 o posterior) y el modelo también es abierto. Sin cuentas, sin claves y sin límite de "
            "tareas; después de la primera descarga funciona sin Internet.</p>"
            "<p><b>Modelo:</b> Qwen3 1.7B (Apache 2.0) afinado para QGIS con un LoRA propio; corre con llama.cpp "
            "(MIT). Los pesos de cada versión se publican en "
            "<a href='https://github.com/ChuyMap07/owen-modelos'>github.com/ChuyMap07/owen-modelos</a>.</p>"
            "<p><b>Código:</b> <a href='https://github.com/ChuyMap07/owen'>github.com/ChuyMap07/owen</a></p>"
            "<p><b>Autor:</b> Jesús Mora · geógrafo (UNAM)</p>") % html.escape(_version()))
        text.setWordWrap(True)
        text.setOpenExternalLinks(True)
        theme.link_color(text, self._t)
        text.setTextFormat(Qt.TextFormat.RichText if hasattr(Qt, "TextFormat") else Qt.RichText)
        lv.addWidget(text)
        lv.addStretch(1)

    # ------------------------------------------------------------------ modelos de IA geoespacial
    def _refresh_ai(self):
        from qgis.PyQt.QtWidgets import QListWidgetItem
        from ..core import geoai_models as gm
        have = gm.installed()
        checked = {self.lst_ai.item(i).data(Qt.ItemDataRole.UserRole if hasattr(Qt, "ItemDataRole") else Qt.UserRole)
                   for i in range(self.lst_ai.count()) if self.lst_ai.item(i).checkState() == _checked()}
        first = self.lst_ai.count() == 0
        self.lst_ai.clear()
        role = Qt.ItemDataRole.UserRole if hasattr(Qt, "ItemDataRole") else Qt.UserRole
        for key, (name, _url, what, _who) in gm.CATALOG.items():
            done = key in have
            text = "%s%s — %s%s" % ("✓ " if done else "", key, what,
                                    tr(" (%.0f MB)") % (have[key] / 1e6) if done else "")
            item = QListWidgetItem(text)
            item.setData(role, key)
            item.setToolTip("%s · %s" % (name, _who))
            if not done:     # los ya descargados no llevan casilla
                flags = item.flags()
                item.setFlags(flags | (Qt.ItemFlag.ItemIsUserCheckable if hasattr(Qt, "ItemFlag") else
                                       Qt.ItemIsUserCheckable))
                item.setCheckState(_checked() if (first and key not in gm.EXPERIMENTAL) or key in checked
                                   else _unchecked())
            self.lst_ai.addItem(item)
        extra = [k for k in have if k not in gm.CATALOG]
        miss = gm.missing_packages()
        self.lbl_ai.setText(tr("Bibliotecas: %s · Descargados: %d de %d%s (%.0f MB).") % (
            "listas" if not miss else tr("faltan %s (se instalan al descargar)") % ", ".join(miss),
            len([k for k in have if k in gm.CATALOG]), len(gm.CATALOG),
            tr(" + %d importado(s)") % len(extra) if extra else "", sum(have.values()) / 1e6))

    def _ai_selected(self):
        role = Qt.ItemDataRole.UserRole if hasattr(Qt, "ItemDataRole") else Qt.UserRole
        return [self.lst_ai.item(i).data(role) for i in range(self.lst_ai.count())
                if self.lst_ai.item(i).checkState() == _checked()]

    def download_ai(self):
        from ..core import geoai_models as gm
        keys = self._ai_selected()
        if not keys and not gm.missing_packages():
            QMessageBox.information(self, "Owen", tr("Marca los modelos que quieres descargar."))
            return
        start_ai_download(keys)
        self._ai_poll()

    def stop_ai(self):
        task = _AI_STATE.get("task")
        if task is not None:
            try:
                task.cancel()
            except RuntimeError:
                pass

    def _ai_poll(self):
        task = _AI_STATE.get("task")
        running = task is not None and not _AI_STATE.get("done")
        self.b_ai_get.setEnabled(not running)
        self.b_ai_stop.setVisible(running)
        self.pb_ai.setVisible(running)
        if running:
            try:
                self.pb_ai.setValue(int(task.progress()))
                self.pb_ai.setFormat("%s… %%p%%" % (task.label or "preparando"))
            except RuntimeError:
                pass
        if _AI_STATE.get("refresh"):
            _AI_STATE["refresh"] = False
            self._refresh_ai()
        elif self.lst_ai.count() == 0:
            self._refresh_ai()

    def backup_ai(self):
        from qgis.PyQt.QtWidgets import QFileDialog
        from ..core import geoai_models as gm
        path, _ = QFileDialog.getSaveFileName(self, tr("Respaldar modelos de IA"), "modelos_ia_owen.zip",
                                              tr("ZIP (*.zip)"))
        if not path:
            return
        try:
            n = gm.backup(path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Owen", tr("No pude respaldar: %s") % exc)
            return
        QMessageBox.information(self, "Owen", tr("Guardé %d modelo(s) en:\n%s") % (n, path))

    def import_ai(self):
        from qgis.PyQt.QtWidgets import QFileDialog
        from ..core import geoai_models as gm
        paths, _ = QFileDialog.getOpenFileNames(self, tr("Importar modelos de IA"), "",
                                                tr("Modelos o respaldo (*.onnx *.zip)"))
        if not paths:
            return
        try:
            keys = gm.import_files(paths)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Owen", tr("No pude importar: %s") % exc)
            return
        self._refresh_ai()
        QMessageBox.information(self, "Owen", tr("Importé: %s.") % (", ".join(keys) or tr("nada (no había .onnx)")))

    def _fill_models(self, selected):
        self.cb_model.blockSignals(True)
        self.cb_model.clear()
        rec = recommend_model(self.installer.models(), self.ram, self.installer.default_model_id())
        models = self.installer.models()
        if settings.OFFICIAL_ONLY:
            models = [self.installer.model(self.installer.official_id(self.who.key))]
            rec = None
        for m in models:
            label = tr("%s · %.1f GB") % (tr(m["name"]), m["size_gb"])
            if m["id"] == rec:
                label += tr("  ✓ recomendado para tu equipo")
            self.cb_model.addItem(label, m["id"])
        idx = self.cb_model.findData(selected)
        self.cb_model.setCurrentIndex(max(idx, 0))
        self.cb_model.blockSignals(False)

    # ------------------------------------------------------------------ con quién hablar (Owen, María)
    def _build_assistants(self, lay):
        """Una tarjeta por asistente. Mientras sólo esté publicado el modelo de Owen no aparece nada."""
        from ..core import persona
        from . import theme
        ids = self.installer.official_ids() if settings.OFFICIAL_ONLY else {"owen": None}
        self.assistants = {}
        chosen = str(settings.get("assistant", "") or "owen")
        self.who = persona.KNOWN[chosen if chosen in ids else "owen"]
        if len(ids) < 2:
            return
        from qgis.PyQt.QtGui import QIcon
        from qgis.PyQt.QtWidgets import QToolButton
        from .mascot import logo_path
        title = QLabel("<b>%s</b>" % html.escape(tr("¿Con quién quieres trabajar?")))
        lay.addWidget(title)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.assistant_group = QButtonGroup(self)
        expanding = getattr(QSizePolicy, "Policy", QSizePolicy)
        for key, model_id in ids.items():
            who, entry = persona.KNOWN[key], self.installer.model(model_id)
            b = QToolButton()
            b.setCheckable(True)
            b.setIcon(QIcon(logo_path(who)))
            b.setIconSize(QSize(48, 48))
            b.setToolButtonStyle(getattr(Qt, "ToolButtonStyle", Qt).ToolButtonTextUnderIcon)
            b.setText("%s\n%s\n%s" % (who.name, tr(who.desc), tr("%.1f GB · desde %d GB de RAM") % (
                entry.get("size_gb") or 0, entry.get("ram_gb") or 0)))
            b.setSizePolicy(expanding.Expanding, expanding.Fixed)
            b.setMinimumHeight(128)
            b.setStyleSheet(
                "QToolButton { background: %(bg_elevated)s; color: %(text_primary)s; border: 1px solid %(border_subtle)s;"
                " border-radius: 10px; padding: 10px; } QToolButton:hover { border-color: %(accent)s; }"
                " QToolButton:checked { border: 2px solid %(accent)s; background: %(accent_soft)s; }" % self._t)
            b.setChecked(key == self.who.key)
            b.clicked.connect(lambda _on=False, k=key: self._pick_assistant(k))
            self.assistant_group.addButton(b)
            self.assistants[key] = b
            row.addWidget(b)
        lay.addLayout(row)

    def _pick_assistant(self, key):
        from ..core import persona
        if self._worker is not None:                 # se está descargando el modelo del otro
            self.assistants[self.who.key].setChecked(True)
            return
        self.who = persona.KNOWN[key]
        self._fill_models(self.installer.official_id(key))
        self._voice_labels()
        self._refresh_local()

    def _voice(self, text):
        from ..core import persona
        return persona.voice(text, self.who)

    def _voice_labels(self):
        if settings.OFFICIAL_ONLY:
            self.rb_local.setText(tr("Modelo entrenado de Owen (recomendado)") if self.who.key == "owen"
                                  else tr("Modelo entrenado de %s") % self.who.name)
            self.b_catalog.setToolTip(self._voice(tr("Revisa si hay una versión nueva del modelo de Owen. Al instalarla se "
                                                     "borra la anterior.")))

    def _load(self):
        self._fill_models(settings.model_id(self.installer) if len(self.assistants) < 2
                          else self.installer.official_id(self.who.key))
        mode = settings.mode()
        {settings.MODE_RULES: self.rb_rules,
         settings.MODE_OLLAMA: self.rb_local if settings.OFFICIAL_ONLY else self.rb_ollama}.get(
            mode, self.rb_local).setChecked(True)
        self.ed_url.setText(settings.ollama_url())
        self.ed_omodel.setText(settings.ollama_model())
        self.chk_learn.setChecked(settings.learning_enabled())
        self.chk_mascot.setChecked(settings.mascot_enabled())
        self.chk_prewarm.setChecked(settings.prewarm_enabled())
        self.chk_glide.setChecked(settings.glide_enabled())
        self.chk_class.setChecked(settings.class_mode())
        from ..core import maps
        self.chk_maps.setChecked(maps.enabled())
        from ..core import symbology
        self.chk_symbology.setChecked(symbology.enabled())
        from ..core import i18n
        idx = self.cb_lang.findData(i18n.preference())
        self.cb_lang.setCurrentIndex(max(0, idx))
        from ..core import share
        self.chk_share.setChecked(share.enabled())
        self._refresh_memory()
        self._refresh_failures()
        self._mode_changed()
        self._refresh_local()

    def _mode_changed(self, *_):
        self.local_panel.setEnabled(self.rb_local.isChecked())
        self.ollama_panel.setVisible(self.rb_ollama.isChecked() and not settings.OFFICIAL_ONLY)

    def _refresh_memory(self):
        count = len(settings.memory())
        self.b_forget.setText(tr("Olvidar (1 ejemplo)") if count == 1 else tr("Olvidar (%d ejemplos)") % count)
        self.b_forget.setEnabled(count > 0)

    def _refresh_local(self, *_):
        model_id = self.cb_model.currentData()
        if not model_id:
            return
        m = self.installer.model(model_id)
        warn = ""
        if self.ram and m.get("ram_gb", 0) > self.ram + 0.5:
            warn = tr(" <b style='color:#c62828'>Tu equipo tiene menos RAM de la recomendada.</b>")
        self.lbl_desc.setText(tr("%s Recomendado: %d GB de RAM. Licencia %s.%s")
                              % (html.escape(tr(m["desc"])), m["ram_gb"], m.get("license", "?"), warn))
        rt = self.installer.runtime_installed()
        mi = self.installer.model_installed(model_id)
        if rt and mi:
            self.lbl_state.setText(tr("<span style='color:#2e7d32'>● Instalado. Funciona sin Internet.</span>"))
        else:
            missing = []
            if not rt:
                missing.append(tr("motor llama.cpp (≈ 30 MB)"))
            if not mi:
                missing.append(tr("modelo (%.1f GB)") % m["size_gb"])
            if mi is False and settings.OFFICIAL_ONLY and self.installer.update_pending(self.who.key):
                self.lbl_state.setText(self._voice(tr("<b>Hay una versión nueva del modelo de Owen (%.1f GB).</b> Pulsa "
                                                      "«Actualizar»: se instala la nueva y se borra la anterior."))
                                       % m["size_gb"])
            else:
                self.lbl_state.setText(tr("○ Falta descargar: %s. Se hace una sola vez.") % ", ".join(missing))
        busy = self._worker is not None
        self.b_install.setEnabled(not (rt and mi) and not busy)
        self.b_install.setText(tr("Instalado") if rt and mi else
                               tr("Actualizar") if settings.OFFICIAL_ONLY and self.installer.update_pending(self.who.key)
                               else tr("Instalar"))
        self.b_delete.setEnabled((mi or bool(m.get("local"))) and not busy)
        self.b_delete.setText(tr("Quitar de la lista") if m.get("local") else tr("Eliminar modelo"))
        self.b_import.setEnabled(not busy)

    # ------------------------------------------------------------ acciones
    def install(self):
        model_id = self.cb_model.currentData()
        m = self.installer.model(model_id)
        free = free_disk_gb(settings.data_dir())
        if free is not None and free < m["size_gb"] * 1.2 + 0.2:
            QMessageBox.warning(self, "Owen", tr("No hay espacio suficiente: se necesitan unos %.1f GB y hay %.1f GB.")
                                % (m["size_gb"] * 1.2 + 0.2, free))
            return
        if self._worker is not None:
            return
        self.progress.setRange(0, 0)
        self.progress.show()
        self.b_cancel.show()
        self._worker = InstallWorker(self.installer, model_id, self)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(self._on_installed)
        self._worker.failed.connect(self._on_failed)
        self._refresh_local()
        self._worker.start()

    def cancel_install(self):
        if self._worker:
            self._worker.cancel()

    def _on_progress(self, label, done, total):
        if total > 0:
            self.progress.setRange(0, 1000)
            self.progress.setValue(int(1000 * done / total))
            self.progress.setFormat(tr("%s — %.0f / %.0f MB") % (label, done / 1e6, total / 1e6))
        else:
            self.progress.setRange(0, 0)
            self.progress.setFormat(label)
        self.progress.setToolTip(label)

    def _finish(self):
        self._worker = None
        self.b_selftest.setEnabled(True)
        self.progress.hide()
        self.b_cancel.hide()
        self._refresh_local()

    def _on_installed(self):
        extra = ""
        if settings.OFFICIAL_ONLY:
            official = self.installer.official_id(self.who.key)
            if self.installer.model_installed(official):
                settings.set_("assistant", self.who.key)
                from ..providers.llamacpp import SERVER
                SERVER.stop()                       # suelta el archivo del modelo anterior antes de borrarlo
                removed = self.installer.remove_others(official)
                settings.set_("model_id", official)
                if removed:
                    extra = " " + tr("Borré la versión anterior del modelo (%s).") % ", ".join(removed)
        self._finish()
        QMessageBox.information(self, "Owen", self._voice(tr("¡Listo! Owen ya funciona sin Internet.")) + extra)

    def _on_failed(self, error):
        self._finish()
        QMessageBox.warning(self, "Owen", error)

    def import_file(self):
        """Usa un .gguf de la computadora tal como está (sin copiarlo) y lo agrega a la lista de modelos.

        Así no hace falta espacio extra en disco y los modelos anteriores (p. ej. la v1) se conservan para
        compararlos con el autoexamen.
        """
        import os
        from qgis.PyQt.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(self, tr("Elige el modelo (.gguf)"), os.path.expanduser("~"),
                                              tr("Modelos GGUF (*.gguf)"))
        if not path:
            return
        if "download" in path.lower() or "descarga" in path.lower():
            if QMessageBox.question(
                    self, "Owen", "El modelo se usará desde esa carpeta, sin copiarlo. Si después limpias "
                    "«Descargas», Owen ya no lo encontrará.\n\nRecomendado: muévelo antes a una carpeta fija "
                    "(p. ej. Documentos\\Owen) y elígelo desde ahí.\n\n¿Usarlo desde Descargas de todos "
                    "modos?") != _yes():
                return
        try:
            model_id = self.installer.add_local_model(path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Owen", str(exc))
            return
        self._fill_models(model_id)
        self._refresh_local()
        extra = "" if self.installer.runtime_installed() else (
            tr(" Falta el motor (≈ 30 MB): pulsa «Instalar» para descargarlo."))
        QMessageBox.information(self, "Owen", tr("Listo: «%s» está en la lista de modelos y quedó elegido. Pulsa "
                                "«Guardar» para usarlo.%s") % (tr(self.installer.model(model_id)["name"]), extra))

    def delete_model(self):
        model_id = self.cb_model.currentData()
        local = self.installer.model(model_id).get("local")
        question = (tr("¿Quitar este modelo de la lista? El archivo .gguf no se borra.") if local else
                    tr("¿Eliminar el modelo del disco? Podrás descargarlo de nuevo."))
        if QMessageBox.question(self, "Owen", question) != _yes():
            return
        from ..providers.llamacpp import SERVER
        SERVER.stop()
        try:
            self.installer.delete_model(model_id)
        except OSError as exc:
            QMessageBox.warning(self, "Owen", str(exc))
        if local:
            self._fill_models(self.installer.default_model_id())
        self._refresh_local()

    def update_catalog(self):
        wait = getattr(Qt, "WaitCursor", None)
        QApplication.setOverrideCursor(wait if wait is not None else Qt.CursorShape.WaitCursor)
        try:
            newer = self.installer.update_catalog()
        except Exception as exc:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Owen", str(exc))
            return
        QApplication.restoreOverrideCursor()
        if settings.OFFICIAL_ONLY:
            official = self.installer.official_id(self.who.key)
            self._fill_models(official)
            self._refresh_local()
            if self.installer.model_installed(official):
                QMessageBox.information(self, "Owen", self._voice(
                    tr("Ya tienes la versión más reciente del modelo de Owen.")))
            elif QMessageBox.question(self, "Owen", self._voice(tr(
                    "Hay una versión nueva del modelo de Owen (%.1f GB). ¿Instalarla ahora? Al terminar se borra "
                    "la anterior.")) % self.installer.model(official)["size_gb"]) == _yes():
                self.install()
            return
        if newer:
            self._fill_models(self.cb_model.currentData())
            self._refresh_local()
            QMessageBox.information(self, "Owen", tr("Hay modelos nuevos en la lista."))
        else:
            QMessageBox.information(self, "Owen", tr("Ya tienes la lista de modelos más reciente."))

    # ---------------------------------------------------- mejorar el modelo
    def _refresh_failures(self):
        counts = settings.failures().summary()
        total = sum(counts.values())
        if not total:
            self.lbl_fail.setText(tr("No hay fallos registrados. Owen guarda automáticamente lo que sale mal "
                                  "(y lo que marques con 👎) para convertirlo en nuevas lecciones."))
            return
        from ..core.feedback import KINDS
        detail = ", ".join("%s: %d" % (KINDS.get(k, k).lower(), v) for k, v in sorted(counts.items()))
        self.lbl_fail.setText(tr("<b>%d casos registrados</b> (%s). Expórtalos y compártelos para entrenar la "
                              "siguiente versión del modelo.") % (total, html.escape(detail)))

    def _test_chat(self):
        """Función chat del modelo elegido en este diálogo (sin el motor de reglas)."""
        import os
        if self.rb_rules.isChecked():
            raise RuntimeError(tr("El modo «Sólo reglas» no usa modelo: elige el asistente local u Ollama."))
        if self.rb_ollama.isChecked():
            from ..providers.ollama import OllamaProvider
            prov = OllamaProvider(self.ed_omodel.text().strip(), self.ed_url.text().strip())
        else:
            from ..providers.llamacpp import LlamaCppProvider
            model_id = self.cb_model.currentData()
            prov = LlamaCppProvider(self.installer, model_id, os.path.join(settings.data_dir(), "logs"))
        ok, msg = prov.status()
        if not ok:
            raise RuntimeError(msg)
        return prov.chat

    def run_selftest(self):
        from ..core.selftest import load_cases
        if self._worker is not None:
            return
        try:
            chat = self._test_chat()
            cases = load_cases(settings.selftest_path())
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Owen", str(exc))
            return
        if QMessageBox.question(self, "Owen", "El modelo resolverá %d tareas de prueba (no se modifica tu "
                                "proyecto). Puede tardar 10–30 minutos según tu equipo. ¿Empezar?"
                                % len(cases)) != _yes():
            return
        self.progress.setRange(0, len(cases))
        self.progress.setValue(0)
        self.progress.setFormat(tr("Autoexamen: %v / %m"))
        self.progress.show()
        self.b_cancel.show()
        self._worker = SelfTestWorker(chat, cases, self)
        self._worker.progress.connect(self._on_selftest_progress)
        self._worker.finished_ok.connect(self._on_selftest_done)
        self._worker.failed.connect(self._on_failed)
        self.b_selftest.setEnabled(False)
        self._refresh_local()
        self._worker.start()

    def run_battery(self):
        from ..core import bateria_real
        if bateria_real.state.get("running"):
            return
        if QMessageBox.question(self, "Owen", tr(
                "Owen ejecutará %d peticiones típicas (cargar cartas, índices, clima, estilos, layout) con los datos "
                "que ya descargaste. Al terminar quita las capas y layouts que agregó y te muestra qué falló. "
                "¿Empezar?") % len(bateria_real.CASES)) != _yes():
            return
        self.progress.setRange(0, len(bateria_real.CASES))
        self.progress.setValue(0)
        self.progress.show()
        self.b_battery.setEnabled(False)

        def progress(i, n, text):
            self.progress.setValue(i)
            self.progress.setFormat(tr("Batería real: %d / %d") % (i + 1, n))

        def done(text, path):
            self.progress.hide()
            self.b_battery.setEnabled(True)
            from qgis.PyQt.QtWidgets import QDialog, QPlainTextEdit, QVBoxLayout
            dlg = QDialog(self)
            dlg.setWindowTitle(tr("Owen — batería real"))
            dlg.resize(820, 560)
            box = QPlainTextEdit(text)
            box.setReadOnly(True)
            QVBoxLayout(dlg).addWidget(box)
            dlg.show()
        from qgis.utils import iface
        tools = None
        try:
            from qgis.utils import plugins
            tools = plugins["owen"].get_tools()
        except Exception:  # noqa: BLE001
            tools = None
        bateria_real.start(iface, tools=tools, on_progress=progress, on_done=done)

    def _on_selftest_progress(self, i, n, secs):
        self.progress.setValue(i)
        self.progress.setFormat(tr("Autoexamen: %d / %d  (≈ %d s por tarea)") % (i, n, secs))

    def _on_selftest_done(self, summary, failures):
        self._finish()
        self.b_selftest.setEnabled(True)
        log = settings.failures()
        for f in failures:
            log.add("autoexamen", f["request"], messages=f["messages"], detail={
                "tipo": f["template"], "esperado": f["expected"], "obtenido": f["got"][:2000]})
        self._refresh_failures()
        import os
        try:
            with open(os.path.join(settings.data_dir(), "autoexamen_ultimo.txt"), "w", encoding="utf-8") as fh:
                fh.write(summary["report"])
        except OSError:
            pass
        o = summary["overall"]
        QMessageBox.information(self, tr("Owen — autoexamen"), (
            tr("Tareas resueltas correctamente: %.0f%% (%d tareas)\n"
            "JSON válido %.0f%% · acción correcta %.0f%% · herramientas correctas %.0f%%\n\n"
            "Las %d tareas falladas se guardaron como casos para mejorar el modelo.\n\n%s"))
            % (o["args"], summary["n"], o["valid"], o["action"], o["tools"], len(failures),
               summary["report"].split("\n\n", 1)[-1]))

    def export_failures(self):
        import os
        from qgis.PyQt.QtWidgets import QFileDialog
        log = settings.failures()
        if not len(log):
            QMessageBox.information(self, "Owen", tr("No hay fallos registrados todavía."))
            return
        path, _ = QFileDialog.getSaveFileName(self, tr("Guardar casos"), os.path.join(
            os.path.expanduser("~"), "owen_fallos.jsonl"), tr("Casos de Owen (*.jsonl)"))
        if not path:
            return
        with_ctx = QMessageBox.question(
            self, "Owen", "¿Incluir los nombres de capas y campos de tus proyectos? Ayudan a entender los "
            "fallos; si son confidenciales, elige «No».") == _yes()
        n = log.export(path, include_context=with_ctx)
        QMessageBox.information(self, "Owen", tr("Guardé %d casos en:\n%s\n\nCompártelo para crear nuevas "
                                                  "lecciones de entrenamiento.") % (n, path))

    def clear_failures(self):
        if QMessageBox.question(self, "Owen", "¿Borrar todos los fallos registrados?") == _yes():
            settings.failures().clear()
            self._refresh_failures()

    def _test_share(self):
        from ..core import share
        from qgis.PyQt.QtWidgets import QApplication
        QApplication.setOverrideCursor(_wait_cursor())
        try:
            ok, msg = share.send_test()
        finally:
            QApplication.restoreOverrideCursor()
        if ok:
            QMessageBox.information(self, "Owen", tr("Listo: el reporte de prueba llegó. ") + msg)
        else:
            QMessageBox.warning(self, "Owen", tr("No se pudo enviar: %s") % msg)

    def clear_memory(self):
        if self._scope is not settings.memory():
            return
        self._scope.clear()
        self._refresh_memory()

    def save(self):
        if self.project_note.text().strip() != self._scope.note:
            if not settings.set_project_note(self._scope, self.project_note.text()):
                QMessageBox.warning(self, "Owen", tr("Revisa el proyecto activo y evita incluir datos de acceso o rutas."))
                return
        mode = (settings.MODE_RULES if self.rb_rules.isChecked() else
                settings.MODE_OLLAMA if self.rb_ollama.isChecked() else settings.MODE_LOCAL)
        settings.set_("mode", mode)
        settings.set_("model_id", self.cb_model.currentData())
        if len(self.assistants) > 1:
            settings.set_("assistant", self.who.key)
        settings.set_("ollama_url", self.ed_url.text().strip())
        settings.set_("ollama_model", self.ed_omodel.text().strip())
        settings.set_("learning", "true" if self.chk_learn.isChecked() else "false")
        for key, chk in (("mascot", self.chk_mascot), ("prewarm", self.chk_prewarm), ("glide", self.chk_glide),
                         ("class_mode", self.chk_class), ("multimap", self.chk_maps), ("simbologia", self.chk_symbology)):
            settings.set_(key, "true" if chk.isChecked() else "false")
        from ..core import i18n
        new_lang = self.cb_lang.currentData()
        if new_lang != i18n.preference():
            i18n.set_lang(new_lang)
            target = new_lang if new_lang in i18n.LANGS else i18n.qgis_lang()
            if target != i18n.lang():
                QMessageBox.information(self, "Owen", i18n.tr("Reinicia QGIS para ver Owen en el nuevo idioma.",
                                                              target))
        from ..core import share
        if share.available():
            share.set_enabled(self.chk_share.isChecked())
        settings.set_("first_run_done", "true")
        if mode == settings.MODE_LOCAL and not (self.installer.runtime_installed()
                                                and self.installer.model_installed(self.cb_model.currentData())):
            if settings.persona(self.installer).key != self.who.key:
                QMessageBox.information(self, "Owen", tr("Falta descargar el modelo de %s. Mientras tanto sigues con Owen.")
                                        % self.who.name)
            else:
                QMessageBox.information(self, "Owen", self._voice(tr("Mientras no instales el modelo, Owen funcionará "
                                                                     "sólo con reglas (órdenes comunes).")))
        self.accept()

    def reject(self):
        if self._worker:
            self._worker.cancel()
            self._worker.wait(5000)
        super().reject()
