"""Ventana «Fuentes de datos» de Owen: información oficial que Owen puede bajar a tu computadora.

Diseño propio: a la izquierda las fuentes (por ahora INEGI) y a la derecha sus conjuntos de datos. Lo mismo se
puede pedir en el chat («descarga las cartas H13A11 y G14C15»).
"""

import html
import os

from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                                 QListWidgetItem, QProgressBar, QPushButton, QScrollArea, QStackedWidget, QTextBrowser,
                                 QVBoxLayout, QWidget)

from ..core import settings
from ..core.i18n import tr

from . import icons as _icons, theme as _theme

T = _theme.tokens()
TEAL = T["accent"]
MUTED = T["text_secondary"]
CARD_QSS = ("#%%s { border: 1px solid %s; border-radius: 8px; background-color: %s; }"
            % (T["border_subtle"], T["bg_surface"]))
LOGO = (44, 32)                     # tamaño de todas las tarjetas de logotipo
SOURCES = [
    {"key": "inegi", "name": "INEGI", "tag": "Topografía y censo"},
    {"key": "smn", "name": "SMN · CONAGUA", "tag": "Clima y estaciones"},
    {"key": "sgm", "name": "SGM", "tag": "Geología"},
    {"key": "conabio", "name": "CONABIO", "tag": "Áreas protegidas"},
    {"key": "ssn", "name": "SSN · UNAM", "tag": "Sismos"},
    {"key": "paises", "name": "Otros países", "tag": "Cartas de Latinoamérica"},
]
# Fuentes que antes sólo se pedían en el chat (ui/sources_world.py): van después de las de México y de «Otros países».
from .sources_world import PAGES as _WORLD  # noqa: E402
SOURCES[5:5] = [{"key": p["key"], "name": p["nav"], "tag": p["tag"]} for p in _WORLD if p["key"] == "cenapred"]
SOURCES += [{"key": p["key"], "name": p["nav"], "tag": p["tag"]} for p in _WORLD if p["key"] != "cenapred"]


def _no_frame():
    return getattr(QFrame, "NoFrame", None) or QFrame.Shape.NoFrame


LOGOS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "resources", "sources")


def _logo(key, text, scale=1.5):
    """Logo de la fuente en una tarjeta blanca de la misma proporción que las del menú, dibujada a la resolución real
    de la pantalla (nítida con el escalado de Windows); si no hay archivo, una insignia con el nombre."""
    from .logo_tile import logo_card, screen_ratio
    width, height = int(LOGO[0] * scale), int(LOGO[1] * scale)
    pix = logo_card(key, width, height, screen_ratio(), radius=6 * scale)
    lab = QLabel()
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lab.setFixedSize(width, height)
    if pix is not None:
        lab.setPixmap(pix)
        lab.setStyleSheet("background: transparent;")
    else:
        lab.setText(text)
        lab.setStyleSheet("background:%s; color:white; border-radius:9px; font-weight:600; font-size:11px;" % TEAL)
    return lab


def _title(name, subtitle):
    """Encabezado de la página: nombre grande y descripción en gris."""
    lab = QLabel("<div style='font-size:18px; font-weight:600'>%s</div>"
                 "<div style='color:%s; font-size:12px; margin-top:2px'>%s</div>" % (
                     html.escape(name), MUTED, html.escape(subtitle)))
    lab.setWordWrap(True)
    return lab


def _head(key, name, subtitle):
    row = QHBoxLayout()
    row.setSpacing(14)
    row.addWidget(_logo(key, name))
    row.addWidget(_title(name, subtitle), 1)
    return row


def _scroll(page):
    """La página se desplaza cuando la ventana es baja, en vez de encimar o cortar sus textos."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(_no_frame())
    area.setWidget(page)
    return area


def _fit_summary(browser):
    """Caja de resumen: oculta mientras está vacía; crece con lo descargado (hasta 300 px)."""
    _theme.link_color(browser, T)

    def fit():
        doc = browser.document()
        empty = doc.isEmpty() or not browser.toPlainText().strip()
        browser.setVisible(not empty)
        doc.setTextWidth(max(200, browser.viewport().width()))
        browser.setFixedHeight(int(min(300, max(80, doc.size().height() + 24))))
    browser.textChanged.connect(fit)
    fit()
    return browser


def _md_html(text):
    """Mensaje de Owen (markdown sencillo) → HTML con las rutas y ligas que se pueden abrir."""
    import re
    out = []
    for line in str(text).splitlines():
        h = html.escape(line)
        h = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", h)
        h = re.sub(r"(https?://[^\s<]+)", r"<a href='\1'>\1</a>", h)
        h = re.sub(r"(?<![\w/'])([A-Za-z]:\\[^\s<(]+)", lambda m: "<a href='%s'>%s</a>" % (
            QUrl.fromLocalFile(m.group(1).rstrip(".,")).toString(), m.group(1)), h)
        out.append(("&nbsp;&nbsp;• " + h[2:]) if line.startswith("- ") else h)
    return "<br>".join(out)


class SourcesDialog(QDialog):
    def __init__(self, qtools=None, parent=None):
        super().__init__(parent)
        self.qtools = qtools
        self._busy = False
        self._stop = False
        self.setWindowTitle(tr("Owen · Fuentes de datos"))
        self.setMinimumSize(780, 560)
        _theme.dress(self, T, "OwenSourcesDialog")
        self._build()
        # Ninguna página necesita desplazarse de lado, tampoco en los idiomas de textos más largos.
        wide = max(self.pages.widget(i).widget().minimumSizeHint().width() for i in range(self.pages.count()))
        self.setMinimumWidth(max(780, self.nav.width() + 24 + wide + 16))
        self.resize(960, 720)

    # ---------------------------------------------------------------- UI
    def _build(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        side = QWidget()
        side.setObjectName("owenSrcSide")
        side.setStyleSheet("#owenSrcSide { background-color: %s; border-right: 1px solid %s; }" % (
            T["bg_side"], T["border_subtle"]))
        sv = QVBoxLayout(side)
        sv.setContentsMargins(12, 18, 12, 12)
        heading = QLabel(tr("Fuentes de datos"))
        heading.setStyleSheet("font-size: 16px; font-weight: 600; padding-left: 8px;")
        sv.addWidget(heading)
        hint = QLabel(tr("Información oficial que Owen descarga a tu computadora."))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: %s; font-size: 11px; padding-left: 10px;" % MUTED)
        sv.addWidget(hint)
        sv.addSpacing(6)
        self.nav = QListWidget()
        self.nav.setFixedWidth(236)
        from .logo_tile import logo_card, screen_ratio
        from .widgets import PICTURE, SECTION, style_nav
        style_nav(self.nav, T, 48)
        groups = {"inegi": tr("México"), "paises": tr("Otros países y el mundo")}
        for s in SOURCES:
            it = QListWidgetItem("%s\n%s" % (tr(s["name"]), tr(s["tag"])))
            it.setData(PICTURE, logo_card(s["key"], LOGO[0], LOGO[1], screen_ratio(), radius=6))
            it.setData(SECTION, groups.get(s["key"]))
            self.nav.addItem(it)
        sv.addWidget(self.nav, 1)
        self.finder = _theme.set_class(QPushButton(tr("Buscador mundial")), "primary")
        self.finder.clicked.connect(self._finder)
        self.finder.setEnabled(self.qtools is not None)
        sv.addWidget(self.finder)
        self.zones = _theme.set_class(QPushButton(tr("Buscar por zona")), "secondary")
        self.zones.clicked.connect(self._zones)
        self.zones.setEnabled(self.qtools is not None)
        sv.addWidget(self.zones)
        soon = QLabel(tr("Más países muy pronto."))
        soon.setStyleSheet("color: %s; font-size: 11px; padding-left: 10px;" % MUTED)
        sv.addWidget(soon)
        outer.addWidget(side)
        from .sources_mexico import MexicoPages
        self.mx = MexicoPages(self, CARD_QSS, MUTED, _head, _fit_summary, _md_html)
        self.pages = QStackedWidget()
        self.pages.addWidget(_scroll(self._inegi_page()))
        self.pages.addWidget(_scroll(self._smn_page()))
        self.pages.addWidget(_scroll(self._sgm_page()))
        self.pages.addWidget(_scroll(self.mx.page(self._mx_spec("conabio"))))
        self.pages.addWidget(_scroll(self.mx.page(self._mx_spec("ssn"))))
        from .sources_world import PAGES as world, WorldPages
        self.world = WorldPages(self, CARD_QSS, MUTED, _head, _fit_summary, _md_html)
        specs = {p["key"]: p for p in world}
        self.pages.addWidget(_scroll(self.world.page(specs["cenapred"])))
        self.pages.addWidget(_scroll(self._countries_page()))
        for key in ("censos", "mundo", "abiertos"):
            self.pages.addWidget(_scroll(self.world.page(specs[key])))
        outer.addWidget(self.pages, 1)
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.nav.setCurrentRow(0)

    def _finder(self):
        if not self._busy:
            from .finder_dialog import FinderDialog
            FinderDialog(self.qtools, self).exec()

    def _zones(self):
        if not self._busy:
            from .zone_dialog import ZoneDialog
            ZoneDialog(self.qtools, self).exec()

    @staticmethod
    def _mx_spec(key):
        from .sources_mexico import PAGES
        return next(p for p in PAGES if p["key"] == key)

    def _inegi_page(self):
        """INEGI: encabezado y una pestaña por conjunto de datos (cartas, Marco, Censo, CEM, uso de suelo)."""
        from qgis.PyQt.QtWidgets import QTabWidget
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 20, 24, 8)
        lay.setSpacing(14)
        lay.addLayout(_head("inegi", "INEGI", tr("Instituto Nacional de Estadística y Geografía")))
        self.inegi_tabs = QTabWidget()
        self.inegi_tabs.setObjectName("owenSegmented")
        self.inegi_tabs.tabBar().setDrawBase(False)
        self.inegi_tabs.addTab(self._inegi_charts(), tr("Cartas"))
        for key in ("marco", "censo", "cem", "usv"):
            spec = self._mx_spec(key)
            self.inegi_tabs.addTab(self.mx.page(spec, head=False), tr(spec["tab"]))
        lay.addWidget(self.inegi_tabs, 1)
        return page

    def _inegi_charts(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 10, 0, 12)
        lay.setSpacing(12)

        card = QFrame()
        card.setObjectName("owenSrcCard")
        card.setStyleSheet(CARD_QSS % "owenSrcCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(10)
        cl.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Cartas topográficas 1:50 000 (vectoriales, SHP)"))))
        about = QLabel(tr("La edición más reciente en SHP de cada carta. Llega ya descomprimida a una carpeta con su "
                          "clave y con un LEEME_Owen.txt con las ligas de INEGI."))
        about.setWordWrap(True)
        about.setStyleSheet("color: %s;" % MUTED)
        cl.addWidget(about)
        row = QHBoxLayout()
        self.codes = QLineEdit()
        self.codes.setPlaceholderText(tr("Claves, p. ej. H13A11, G14C15"))
        self.codes.returnPressed.connect(self.download)
        row.addWidget(self.codes, 1)
        self.btn = QPushButton(tr("Descargar"))
        self.btn.setObjectName("owenPrimary")
        self.btn.setDefault(True)
        self.btn.clicked.connect(self.download)
        row.addWidget(self.btn)
        cl.addLayout(row)
        tools_row = QHBoxLayout()
        b_index = QPushButton(tr("Ver el índice en el mapa"))
        _theme.outline(b_index, _icons.map_icon)
        b_index.setToolTip(tr("Agrega el índice de cartas 1:50 000 con sus claves; las descargadas se ven rellenas."))
        b_index.clicked.connect(self._show_index)
        tools_row.addWidget(b_index)
        b_sel = QPushButton(tr("Usar las seleccionadas"))
        _theme.outline(b_sel, _icons.select_icon)
        b_sel.setToolTip(tr("Pone las claves de las cartas que seleccionaste en el índice."))
        b_sel.clicked.connect(self._use_selected)
        tools_row.addWidget(b_sel)
        b_area = QPushButton(tr("Cartas de la capa activa"))
        _theme.outline(b_area, _icons.layers_icon)
        b_area.setToolTip(tr("Pone las claves de las cartas que caen en la capa activa (un polígono, tu área de "
                             "estudio…), o en sus entidades seleccionadas."))
        b_area.clicked.connect(self._use_area)
        tools_row.addWidget(b_area)
        tools_row.addStretch(1)
        cl.addLayout(tools_row)
        tip = QLabel(tr("Se quedan en tu carpeta de descargas. Después pídele a Owen en el chat lo que quieras "
                        "cargar: «agrega las curvas de nivel de todas las cartas» o «carga los ríos y caminos de "
                        "H13A11»."))
        tip.setWordWrap(True)
        tip.setStyleSheet("color: %s; font-size: 11px;" % MUTED)
        cl.addWidget(tip)
        lay.addWidget(card)

        frow = QHBoxLayout()
        self.folder = QLabel()
        self.folder.setWordWrap(True)
        frow.addWidget(self.folder, 1)
        change = QPushButton(tr("Cambiar…"))
        _theme.set_class(change, "secondary")
        change.clicked.connect(self._change_folder)
        frow.addWidget(change)
        opener = QPushButton(tr("Abrir carpeta"))
        _theme.outline(opener, _icons.folder_icon)
        opener.clicked.connect(lambda: self._open(settings.download_dir() or settings.system_downloads()))
        frow.addWidget(opener)
        lay.addLayout(frow)
        self._show_folder()

        prow = QHBoxLayout()
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.hide()
        prow.addWidget(self.bar, 1)
        self.stop_btn = QPushButton(tr("Detener"))
        _theme.set_class(self.stop_btn, "secondary")
        self.stop_btn.clicked.connect(self._request_stop)
        self.stop_btn.hide()
        prow.addWidget(self.stop_btn)
        lay.addLayout(prow)
        self.status = QLabel()
        self.status.setStyleSheet("color: %s;" % MUTED)
        lay.addWidget(self.status)
        self.out = QTextBrowser()
        self.out.setOpenLinks(False)
        self.out.anchorClicked.connect(lambda url: self._open(url.toLocalFile() if url.isLocalFile()
                                                               else url.toString()))
        _fit_summary(self.out)
        lay.addWidget(self.out)
        lay.addStretch(1)
        src = QLabel(tr("Fuente: INEGI. Respeta sus términos de libre uso de la información."))
        src.setStyleSheet("color: %s; font-size: 11px;" % MUTED)
        lay.addWidget(src)
        return page

    # ------------------------------------------------------------- acciones
    def _show_folder(self):
        path = os.path.normpath(settings.download_dir()) if settings.download_dir() else ""
        self.folder.setText(tr("Se guardan en: <b>%s</b>") % html.escape(path) if path else
                            tr("Se guardan en: (te preguntaré la primera vez; por omisión, Descargas)"))

    def _change_folder(self):
        from ..tools.source_tools import ask_download_dir
        ask_download_dir(self, force=True)
        self._show_folder()

    def _open(self, target):
        if not target:
            return
        if os.path.exists(target):
            QDesktopServices.openUrl(QUrl.fromLocalFile(target))
        else:
            QDesktopServices.openUrl(QUrl(target))

    def _show_index(self):
        from ..tools.source_tools import show_index
        try:
            res = show_index(False, self.qtools)
            self.status.setText(res["message"])
        except Exception as exc:  # noqa: BLE001
            self.status.setText(str(exc))

    def _use_selected(self):
        from ..tools.source_tools import selected_index_codes
        codes = selected_index_codes()
        if codes:
            self.codes.setText(", ".join(codes))
            self.status.setText(tr("%d carta(s) seleccionada(s) en el índice.") % len(codes))
        else:
            self.status.setText(tr("No hay cartas seleccionadas: abre el índice en el mapa y selecciona las que "
                                   "quieras."))

    def _use_area(self):
        from qgis.utils import iface
        from ..tools.source_tools import codes_in_area
        lyr = iface.activeLayer()
        if lyr is None or not hasattr(lyr, "selectedFeatures"):
            self.status.setText(tr("Activa en el panel de capas la capa de tu área (un polígono, p. ej.)."))
            return
        try:
            codes = codes_in_area(lyr)
        except Exception as exc:  # noqa: BLE001
            self.status.setText(str(exc))
            return
        if not codes:
            self.status.setText(tr("Ninguna carta 1:50 000 cae en «%s».") % lyr.name())
            return
        self.codes.setText(", ".join(codes))
        self.status.setText(tr("En «%s» caen %d carta(s).") % (lyr.name(), len(codes)))

    def _request_stop(self):
        self._stop = True
        self.status.setText(tr("Deteniendo…"))

    def _progress(self, pct, text):
        self.bar.setValue(int(max(0, min(100, pct))))
        self.status.setText(text)

    def download(self):
        if self._busy:
            return
        from ..core import inegi
        from ..tools.source_tools import ask_download_dir, download_charts
        codes = inegi.codes_in(self.codes.text())
        if not codes:
            self.status.setText(tr("Escribe claves de carta como H13A11 (letra, dos números, letra A-D y dos números)."))
            return
        if len(codes) > inegi.MAX_CHARTS:
            self.status.setText(tr("Son %d cartas; bájalas de %d en %d como máximo.") % (
                len(codes), inegi.MAX_CHARTS, inegi.MAX_CHARTS))
            return
        root = ask_download_dir(self)
        self._show_folder()
        if not root:
            return
        self._busy, self._stop = True, False
        self.btn.setEnabled(False)
        self.bar.setValue(0)
        self.bar.show()
        self.stop_btn.show()
        try:
            res = download_charts(codes, root, qtools=self.qtools, notify=self._progress,
                                  cancelled=lambda: self._stop)
            self._show_result(res)
        except Exception as exc:  # noqa: BLE001 - ToolError trae el resumen con los motivos
            self.out.setPlainText(str(exc))
            self.status.setText(tr("No se pudo descargar."))
        finally:
            self._busy = False
            self.btn.setEnabled(True)
            self.bar.hide()
            self.stop_btn.hide()

    def _show_result(self, res):
        parts = []
        for c in res.get("charts", []):
            folder = c["folder"]
            parts.append(
                "<p><b>%s</b> — %s (%s %s)%s<br>"
                "%s <a href='%s'>%s</a><br>"
                "%s <a href='%s'>%s</a> · <a href='%s'>%s</a></p>" % (
                    html.escape(c["code"]), html.escape(c["title"]), html.escape(tr("edición")),
                    html.escape(str(c["edition"])),
                    (" — " + html.escape(tr("ya estaba descargada"))) if c.get("already_downloaded") else "",
                    html.escape(tr("Carpeta:")), QUrl.fromLocalFile(folder).toString(), html.escape(folder),
                    html.escape(tr("Ligas:")), html.escape(c["page_url"]), html.escape(tr("Ficha en INEGI")),
                    html.escape(c["download_url"]), html.escape(tr("Liga de descarga"))))
        for e in res.get("errors", []):
            parts.append("<p style='color:#c62828'>✗ <b>%s</b>: %s</p>" % (html.escape(e["code"]),
                                                                           html.escape(e["error"])))
        self.out.setHtml("".join(parts) or html.escape(res.get("message", "")))
        n = len(res.get("charts", []))
        self.status.setText(tr("Listo: %d carta(s) en %s") % (n, res.get("folder", "")))

    # ------------------------------------------------------------------------------------ SMN
    def _smn_page(self):
        from qgis.PyQt.QtWidgets import QCheckBox, QComboBox, QGridLayout
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 20, 24, 16)
        lay.setSpacing(12)
        lay.addLayout(_head("smn", "SMN · CONAGUA", tr("Servicio Meteorológico Nacional")))

        cat = QFrame()
        cat.setObjectName("owenSmnCat")
        cat.setStyleSheet(CARD_QSS % "owenSmnCat")
        cl = QVBoxLayout(cat)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(10)
        cl.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Catálogo de estaciones climatológicas"))))
        self.smn_cat = QLabel()
        self.smn_cat.setWordWrap(True)
        self.smn_cat.setStyleSheet("color: %s;" % MUTED)
        cl.addWidget(self.smn_cat)
        row = QHBoxLayout()
        b_up = QPushButton(tr("Bajar / actualizar catálogo"))
        _theme.outline(b_up, _icons.refresh_icon)
        b_up.clicked.connect(self._smn_update)
        row.addWidget(b_up)
        self.smn_sit = QComboBox()
        for label, value in ((tr("Todas"), None), (tr("Operando"), "operando"), (tr("Suspendidas"), "suspendida")):
            self.smn_sit.addItem(label, value)
        row.addWidget(self.smn_sit)
        b_show = QPushButton(tr("Ver estaciones en el mapa"))
        _theme.outline(b_show, _icons.map_icon)
        b_show.clicked.connect(self._smn_show)
        row.addWidget(b_show)
        row.addStretch(1)
        cl.addLayout(row)
        lay.addWidget(cat)

        dat = QFrame()
        dat.setObjectName("owenSmnDat")
        dat.setStyleSheet(CARD_QSS % "owenSmnDat")
        dl = QVBoxLayout(dat)
        dl.setContentsMargins(16, 14, 16, 14)
        dl.setSpacing(10)
        dl.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Datos por estación"))))
        r1 = QHBoxLayout()
        self.smn_codes = QLineEdit()
        self.smn_codes.setPlaceholderText(tr("Claves de estación, p. ej. 28001, 28165"))
        self.smn_codes.returnPressed.connect(self._smn_download)
        r1.addWidget(self.smn_codes, 1)
        self.smn_btn = QPushButton(tr("Descargar"))
        self.smn_btn.setObjectName("owenPrimary")
        self.smn_btn.clicked.connect(self._smn_download)
        r1.addWidget(self.smn_btn)
        dl.addLayout(r1)
        grid = QGridLayout()
        self.smn_kinds = {}
        from ..core import smn
        for i, (key, _field, label) in enumerate(smn.KINDS):
            box = QCheckBox(tr(label))
            box.setChecked(key in ("diarios", "mensuales", "extremos", "normales_9120"))
            grid.addWidget(box, i // 3, i % 3)
            self.smn_kinds[key] = box
        dl.addLayout(grid)
        r2 = QHBoxLayout()
        b_sel = QPushButton(tr("Usar las seleccionadas"))
        _theme.outline(b_sel, _icons.select_icon)
        b_sel.setToolTip(tr("Pone las claves de las estaciones que seleccionaste en la capa de estaciones."))
        b_sel.clicked.connect(self._smn_selected)
        r2.addWidget(b_sel)
        b_area = QPushButton(tr("Estaciones de la capa activa"))
        _theme.outline(b_area, _icons.layers_icon)
        b_area.setToolTip(tr("Pone las claves de las estaciones que caen en el polígono activo (o en sus "
                             "entidades seleccionadas)."))
        b_area.clicked.connect(self._smn_area)
        r2.addWidget(b_area)
        r2.addStretch(1)
        dl.addLayout(r2)
        tip = QLabel(tr("Cada estación queda en «SMN_Estaciones/<clave>» dentro de tu carpeta de descargas; los "
                        "diarios también en CSV. En el chat: «descarga los datos de las estaciones que caen en "
                        "ese polígono»."))
        tip.setWordWrap(True)
        tip.setStyleSheet("color: %s; font-size: 11px;" % MUTED)
        dl.addWidget(tip)
        lay.addWidget(dat)

        prow = QHBoxLayout()
        self.smn_bar = QProgressBar()
        self.smn_bar.setRange(0, 100)
        self.smn_bar.hide()
        prow.addWidget(self.smn_bar, 1)
        self.smn_stop = QPushButton(tr("Detener"))
        _theme.set_class(self.smn_stop, "secondary")
        self.smn_stop.clicked.connect(self._request_stop)
        self.smn_stop.hide()
        prow.addWidget(self.smn_stop)
        lay.addLayout(prow)
        self.smn_status = QLabel()
        self.smn_status.setWordWrap(True)
        self.smn_status.setStyleSheet("color: %s;" % MUTED)
        lay.addWidget(self.smn_status)
        self.smn_out = QTextBrowser()
        self.smn_out.setOpenLinks(False)
        self.smn_out.anchorClicked.connect(lambda url: self._open(url.toLocalFile() if url.isLocalFile()
                                                                   else url.toString()))
        _fit_summary(self.smn_out)
        lay.addWidget(self.smn_out)
        lay.addStretch(1)
        src = QLabel(tr("Fuente: Servicio Meteorológico Nacional (SMN), CONAGUA. El catálogo se actualiza cada "
                        "semana."))
        src.setStyleSheet("color: %s; font-size: 11px;" % MUTED)
        lay.addWidget(src)
        self._smn_info()
        return page

    def _smn_root(self):
        from ..tools.source_tools import ask_download_dir
        root = ask_download_dir(self)
        self._show_folder()
        return os.path.normpath(root) if root else None

    def _smn_info(self):
        from ..tools.smn_tools import _readme_value, catalog_dir
        root = settings.download_dir()
        week = _readme_value(root, "Catálogo") if root else ""
        if week:
            self.smn_cat.setText(tr("Descargado: %s, en %s") % (week, os.path.normpath(catalog_dir(root))))
        else:
            self.smn_cat.setText(tr("Todavía no lo bajas. Son unas 5,500 estaciones (≈1 MB); Owen lo convierte "
                                    "en SHP con su estilo."))

    def _smn_busy(self, on):
        self._busy = on
        self.smn_btn.setEnabled(not on)
        self.smn_bar.setVisible(on)
        self.smn_stop.setVisible(on)
        if on:
            self._stop = False
            self.smn_bar.setValue(0)

    def _smn_progress(self, pct, text):
        self.smn_bar.setValue(int(max(0, min(100, pct))))
        self.smn_status.setText(text)

    def _smn_update(self):
        if self._busy:
            return
        from ..tools.smn_tools import update_catalog, refresh_stations_style
        root = self._smn_root()
        if not root:
            return
        self._smn_busy(True)
        try:
            out = update_catalog(root, force=False, notify=self._smn_progress, cancelled=lambda: self._stop)
            refresh_stations_style()
            self.smn_status.setText(tr("Catálogo actualizado: %s") % out["title"] if out["updated"] else
                                    tr("El catálogo ya estaba al día: %s") % out["title"])
        except Exception as exc:  # noqa: BLE001
            self.smn_status.setText(str(exc))
        finally:
            self._smn_busy(False)
            self._smn_info()

    def _smn_show(self):
        from ..tools.smn_tools import show_stations
        try:
            res = show_stations(self.qtools, self.smn_sit.currentData(), None, False)
            self.smn_status.setText(res["message"])
        except Exception as exc:  # noqa: BLE001
            self.smn_status.setText(str(exc))
        self._smn_info()

    def _smn_selected(self):
        from ..tools.smn_tools import find_stations_layer
        from qgis.utils import iface
        for lyr in (find_stations_layer(), iface.activeLayer()):
            if lyr is not None and hasattr(lyr, "selectedFeatures") and lyr.selectedFeatureCount() and \
                    lyr.fields().indexOf("CLAVE") >= 0:
                codes = [str(f["CLAVE"]) for f in lyr.selectedFeatures()]
                self.smn_codes.setText(", ".join(codes))
                self.smn_status.setText(tr("%d estación(es) seleccionada(s).") % len(codes))
                return
        self.smn_status.setText(tr("No hay estaciones seleccionadas: abre las estaciones en el mapa y selecciona "
                                   "las que quieras."))

    def _smn_area(self):
        from qgis.utils import iface
        from ..tools.smn_tools import ensure_catalog, stations_in_area
        lyr = iface.activeLayer()
        if lyr is None or not hasattr(lyr, "selectedFeatures"):
            self.smn_status.setText(tr("Activa en el panel de capas la capa de tu área (un polígono, p. ej.)."))
            return
        root = self._smn_root()
        if not root:
            return
        try:
            cat = ensure_catalog(root, notify=self._smn_progress)
            sts = stations_in_area(lyr, cat, self.smn_sit.currentData())
        except Exception as exc:  # noqa: BLE001
            self.smn_status.setText(str(exc))
            return
        if not sts:
            self.smn_status.setText(tr("Ninguna estación del SMN cae en «%s».") % lyr.name())
            return
        self.smn_codes.setText(", ".join(s["CLAVE"] for s in sts))
        ope = sum(1 for s in sts if s.get("SITUACION") == "OPERANDO")
        self.smn_status.setText(tr("En «%s» caen %d estación(es) (%d operando).") % (lyr.name(), len(sts), ope))

    def _smn_download(self):
        if self._busy:
            return
        from ..core import smn
        from ..tools.smn_tools import _attrs, _download_many, ensure_catalog, refresh_stations_style
        codes = smn.stations_in(self.smn_codes.text())
        kinds = [k for k, box in self.smn_kinds.items() if box.isChecked()]
        if not codes:
            self.smn_status.setText(tr("Escribe claves de estación como 28001."))
            return
        if not kinds:
            self.smn_status.setText(tr("Marca qué datos quieres."))
            return
        if len(codes) > smn.MAX_STATIONS:
            self.smn_status.setText(tr("Son %d estaciones; bájalas de %d en %d como máximo.") % (
                len(codes), smn.MAX_STATIONS, smn.MAX_STATIONS))
            return
        root = self._smn_root()
        if not root:
            return
        self._smn_busy(True)
        try:
            cat = ensure_catalog(root, notify=self._smn_progress, cancelled=lambda: self._stop)
            by_code = {str(f["CLAVE"]): f for f in cat.getFeatures()}
            sts = [_attrs(by_code[c]) for c in codes if c in by_code]
            unknown = [c for c in codes if c not in by_code]
            results, errors = _download_many(sts, root, kinds, notify=self._smn_progress,
                                             cancelled=lambda: self._stop)
            refresh_stations_style()
            parts = []
            for r in results:
                st = r["station"]
                folder = r["folder"]
                parts.append("<p><b>%s</b> — %s (%s, %s)<br>%s <a href='%s'>%s</a><br>%s%s</p>" % (
                    html.escape(st["CLAVE"]), html.escape(st.get("NOMBRE") or ""),
                    html.escape(st.get("MUNICIPIO") or ""), html.escape(st.get("ESTADO") or ""),
                    html.escape(tr("Carpeta:")), QUrl.fromLocalFile(folder).toString(), html.escape(folder),
                    " · ".join("<a href='%s'>%s</a>" % (html.escape(u), html.escape(n)) for n, _l, u in r["saved"]
                               if not n.endswith(".csv")),
                    ("<br><span style='color:%s'>%s: %s</span>" % (MUTED, html.escape(tr("Sin")),
                                                                    html.escape(", ".join(r["missing"]))))
                    if r["missing"] else ""))
            for c, e in errors:
                parts.append("<p style='color:#c62828'>✗ <b>%s</b>: %s</p>" % (html.escape(c), html.escape(e)))
            if unknown:
                parts.append("<p style='color:#c62828'>%s: %s</p>" % (html.escape(tr("No están en el catálogo")),
                                                                     html.escape(", ".join(unknown))))
            self.smn_out.setHtml("".join(parts))
            self.smn_status.setText(tr("Listo: %d estación(es) en %s") % (len(results),
                                                                          os.path.join(root, smn.FOLDER)))
        except Exception as exc:  # noqa: BLE001
            self.smn_status.setText(str(exc))
        finally:
            self._smn_busy(False)
            self._smn_info()

    # ------------------------------------------------------------------------------------ SGM
    def _sgm_page(self):
        from qgis.PyQt.QtWidgets import QCheckBox, QComboBox
        from ..core import sgm
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 20, 24, 16)
        lay.setSpacing(12)
        lay.addLayout(_head("sgm", "SGM", tr("Servicio Geológico Mexicano")))

        idx = QFrame()
        idx.setObjectName("owenSgmIdx")
        idx.setStyleSheet(CARD_QSS % "owenSgmIdx")
        il = QVBoxLayout(idx)
        il.setContentsMargins(16, 14, 16, 14)
        il.setSpacing(10)
        il.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Índice de cartas geológico-mineras"))))
        n50 = sum(1 for r in sgm.index().values() if r["escala"] == 50000)
        info = QLabel(tr("%d cartas 1:50 000 y %d cartas 1:250 000 disponibles en PDF (índice del SGM, %s). "
                         "No necesita Internet.") % (n50, len(sgm.index()) - n50, sgm.index_date()))
        info.setWordWrap(True)
        info.setStyleSheet("color: %s;" % MUTED)
        il.addWidget(info)
        row = QHBoxLayout()
        self.sgm_scale = QComboBox()
        self.sgm_scale.addItem("1:50 000", 50000)
        self.sgm_scale.addItem("1:250 000", 250000)
        row.addWidget(self.sgm_scale)
        b_idx = QPushButton(tr("Ver el índice en el mapa"))
        _theme.outline(b_idx, _icons.map_icon)
        b_idx.clicked.connect(self._sgm_index)
        row.addWidget(b_idx)
        row.addStretch(1)
        il.addLayout(row)
        lay.addWidget(idx)

        dw = QFrame()
        dw.setObjectName("owenSgmDw")
        dw.setStyleSheet(CARD_QSS % "owenSgmDw")
        dl = QVBoxLayout(dw)
        dl.setContentsMargins(16, 14, 16, 14)
        dl.setSpacing(10)
        dl.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Descargar y vectorizar"))))
        r1 = QHBoxLayout()
        self.sgm_codes = QLineEdit()
        self.sgm_codes.setPlaceholderText(tr("Claves de carta, p. ej. G14-A61, G14-C67 o G14-8"))
        self.sgm_codes.returnPressed.connect(self._sgm_download)
        r1.addWidget(self.sgm_codes, 1)
        self.sgm_btn = QPushButton(tr("Descargar"))
        self.sgm_btn.setObjectName("owenPrimary")
        self.sgm_btn.clicked.connect(self._sgm_download)
        r1.addWidget(self.sgm_btn)
        dl.addLayout(r1)
        r2 = QHBoxLayout()
        self.sgm_vec = QCheckBox(tr("Vectorizar (contactos, fallas y pliegues, rumbos y echados, y carta de fondo)"))
        self.sgm_vec.setChecked(True)
        r2.addWidget(self.sgm_vec)
        self.sgm_lab = QCheckBox(tr("Etiquetas de las unidades"))
        self.sgm_lab.setChecked(False)
        r2.addWidget(self.sgm_lab)
        r2.addStretch(1)
        dl.addLayout(r2)
        r3 = QHBoxLayout()
        b_sel = QPushButton(tr("Usar las seleccionadas"))
        _theme.outline(b_sel, _icons.select_icon)
        b_sel.setToolTip(tr("Pone las claves de las cartas que seleccionaste en el índice del SGM."))
        b_sel.clicked.connect(self._sgm_selected)
        r3.addWidget(b_sel)
        b_area = QPushButton(tr("Cartas de la capa activa"))
        _theme.outline(b_area, _icons.layers_icon)
        b_area.setToolTip(tr("Pone las claves de las cartas que caen en el polígono activo (o en sus entidades "
                             "seleccionadas)."))
        b_area.clicked.connect(self._sgm_area)
        r3.addWidget(b_area)
        r3.addStretch(1)
        dl.addLayout(r3)
        tip = QLabel(tr("Cada carta queda en «SGM_Cartas/<clave>» dentro de tu carpeta de descargas, con el PDF, lo "
                        "vectorizado y un LEEME con las ligas a sus otros productos (geofísica, geoquímica, "
                        "informe). En el chat: «descarga la carta geológica G14-A61»."))
        tip.setWordWrap(True)
        tip.setStyleSheet("color: %s; font-size: 11px;" % MUTED)
        dl.addWidget(tip)
        lay.addWidget(dw)

        prow = QHBoxLayout()
        self.sgm_bar = QProgressBar()
        self.sgm_bar.setRange(0, 100)
        self.sgm_bar.hide()
        prow.addWidget(self.sgm_bar, 1)
        self.sgm_stop = QPushButton(tr("Detener"))
        _theme.set_class(self.sgm_stop, "secondary")
        self.sgm_stop.clicked.connect(self._sgm_request_stop)
        self.sgm_stop.hide()
        prow.addWidget(self.sgm_stop)
        lay.addLayout(prow)
        self.sgm_status = QLabel()
        self.sgm_status.setWordWrap(True)
        self.sgm_status.setStyleSheet("color: %s;" % MUTED)
        lay.addWidget(self.sgm_status)
        self.sgm_out = QTextBrowser()
        self.sgm_out.setOpenLinks(False)
        self.sgm_out.anchorClicked.connect(lambda url: self._open(url.toLocalFile() if url.isLocalFile()
                                                                   else url.toString()))
        _fit_summary(self.sgm_out)
        lay.addWidget(self.sgm_out)
        lay.addStretch(1)
        src = QLabel(tr("Fuente: Servicio Geológico Mexicano (SGM), cartas geológico-mineras en PDF."))
        src.setStyleSheet("color: %s; font-size: 11px;" % MUTED)
        lay.addWidget(src)
        return page

    def _sgm_root(self):
        from ..tools.source_tools import ask_download_dir
        root = ask_download_dir(self)
        self._show_folder()
        return os.path.normpath(root) if root else None

    def _sgm_index(self):
        from ..tools.sgm_tools import show_index
        root = self._sgm_root()
        if not root:
            return
        try:
            self.sgm_status.setText(show_index(root, self.sgm_scale.currentData())["message"])
        except Exception as exc:  # noqa: BLE001
            self.sgm_status.setText(str(exc))

    def _sgm_selected(self):
        from qgis.utils import iface
        from ..tools.sgm_tools import find_index_layers
        for lyr in find_index_layers() + [iface.activeLayer()]:
            if lyr is not None and hasattr(lyr, "selectedFeatures") and lyr.selectedFeatureCount() and \
                    lyr.fields().indexOf("clave") >= 0 and lyr.fields().indexOf("id_sgm") >= 0:
                codes = [str(f["clave"]) for f in lyr.selectedFeatures()]
                self.sgm_codes.setText(", ".join(codes))
                self.sgm_status.setText(tr("%d carta(s) seleccionada(s) en el índice.") % len(codes))
                return
        self.sgm_status.setText(tr("No hay cartas seleccionadas: abre el índice del SGM en el mapa y selecciona las "
                                   "que quieras."))

    def _sgm_area(self):
        from qgis.utils import iface
        from ..tools.sgm_tools import charts_in_area
        lyr = iface.activeLayer()
        if lyr is None or not hasattr(lyr, "selectedFeatures"):
            self.sgm_status.setText(tr("Activa en el panel de capas la capa de tu área (un polígono, p. ej.)."))
            return
        try:
            rows = charts_in_area(lyr, self.sgm_scale.currentData())
        except Exception as exc:  # noqa: BLE001
            self.sgm_status.setText(str(exc))
            return
        if not rows:
            self.sgm_status.setText(tr("Ninguna carta geológica del SGM cae en «%s».") % lyr.name())
            return
        self.sgm_codes.setText(", ".join(r["clave"] for r in rows))
        self.sgm_status.setText(tr("En «%s» caen %d carta(s).") % (lyr.name(), len(rows)))

    def _sgm_request_stop(self):
        from ..tools import background
        background.cancel_current()
        self.sgm_status.setText(tr("Deteniendo…"))

    def _sgm_download(self):
        if self._busy:
            return
        from ..core import sgm
        from ..tools import background
        codes = sgm.codes_in(self.sgm_codes.text())
        if not codes:
            self.sgm_status.setText(tr("Escribe claves de carta como G14-A61 o G14-8."))
            return
        if self.qtools is None:
            self.sgm_status.setText(tr("Abre Owen primero (el botón del búho) y vuelve a intentarlo."))
            return
        if not self._sgm_root():
            return
        self._busy = True
        self.sgm_btn.setEnabled(False)
        self.sgm_bar.setValue(0)
        self.sgm_bar.show()
        self.sgm_stop.show()
        background.reset_cancel()
        old = getattr(background, "_listener", None)

        def listen(pct, text):
            self.sgm_bar.setValue(int(max(0, min(100, pct))))
            if text:
                self.sgm_status.setText(text)
            if old is not None:
                try:
                    old(pct, text)
                except Exception:  # noqa: BLE001
                    pass
        background.set_progress_listener(listen)
        try:
            res = self.qtools.registry.get("download_sgm_charts").func(
                codes=codes, vectorize=self.sgm_vec.isChecked(), labels=self.sgm_lab.isChecked())
            self.sgm_out.setHtml(_md_html(res["message"]))
            self.sgm_status.setText(tr("Listo: %d carta(s) en %s") % (len(res["charts"]), res["folder"]))
        except Exception as exc:  # noqa: BLE001
            self.sgm_out.setHtml(_md_html(str(exc)))
            self.sgm_status.setText(tr("No se pudo completar."))
        finally:
            background.set_progress_listener(old)
            background.reset_cancel()
            self._busy = False
            self.sgm_btn.setEnabled(True)
            self.sgm_bar.hide()
            self.sgm_stop.hide()

    # ---------------------------------------------------------------- otros países
    def _countries_page(self):
        from qgis.PyQt.QtWidgets import QComboBox
        from ..core import countries as C
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(24, 20, 24, 16)
        lay.setSpacing(12)
        lay.addLayout(_head("paises", tr("Otros países"), tr("Cartografía oficial por hoja, recortada a su área")))

        card = QFrame()
        card.setObjectName("owenCtyCard")
        card.setStyleSheet(CARD_QSS % "owenCtyCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(10)
        r0 = QHBoxLayout()
        r0.addWidget(_theme.field_label(tr("País"), 0))
        self.cty = QComboBox()
        for key in C.ORDER_COUNTRIES:
            c = C.COUNTRIES[key]
            self.cty.addItem("%s — %s (%s)" % (c["name"], c["institution"], c["acronym"]), key)
        self.cty.currentIndexChanged.connect(self._cty_info)
        r0.addWidget(self.cty, 1)
        cl.addLayout(r0)
        self.cty_about = QLabel()
        self.cty_about.setWordWrap(True)
        self.cty_about.setOpenExternalLinks(True)
        _theme.link_color(self.cty_about, T)
        self.cty_about.setStyleSheet("color: %s;" % MUTED)
        cl.addWidget(self.cty_about)
        r1 = QHBoxLayout()
        self.cty_codes = QLineEdit()
        self.cty_codes.returnPressed.connect(self._cty_download)
        r1.addWidget(self.cty_codes, 1)
        self.cty_btn = QPushButton(tr("Descargar"))
        self.cty_btn.setObjectName("owenPrimary")
        self.cty_btn.clicked.connect(self._cty_download)
        r1.addWidget(self.cty_btn)
        cl.addLayout(r1)
        r2 = QHBoxLayout()
        self.cty_idx = QPushButton(tr("Ver el índice en el mapa"))
        _theme.outline(self.cty_idx, _icons.map_icon)
        self.cty_idx.clicked.connect(self._cty_index)
        r2.addWidget(self.cty_idx)
        self.cty_import = QPushButton(tr("Importar guía 1:50 000"))
        _theme.outline(self.cty_import, _icons.download_icon)
        self.cty_import.clicked.connect(self._cty_import)
        r2.addWidget(self.cty_import)
        b_list = QPushButton(tr("Ver lo descargado"))
        _theme.outline(b_list, _icons.list_icon)
        b_list.clicked.connect(self._cty_list)
        r2.addWidget(b_list)
        b_dir = QPushButton(tr("Abrir la carpeta"))
        _theme.outline(b_dir, _icons.folder_icon)
        b_dir.clicked.connect(self._cty_folder)
        r2.addWidget(b_dir)
        r2.addStretch(1)
        cl.addLayout(r2)
        tip = QLabel(tr("Cada hoja queda en un GeoPackage dentro de tu carpeta de descargas (p. ej. «IGN_Peru/24-k»), "
                        "con un LEEME con la fuente. En el chat: «descarga la hoja 24-k de Perú» y luego «carga los "
                        "ríos de la última hoja».") + " " +
                     tr("Con el índice en el mapa, selecciona hojas y pulsa Descargar con el campo vacío."))
        tip.setWordWrap(True)
        tip.setStyleSheet("color: %s; font-size: 11px;" % MUTED)
        cl.addWidget(tip)
        lay.addWidget(card)

        prow = QHBoxLayout()
        self.cty_bar = QProgressBar()
        self.cty_bar.setRange(0, 100)
        self.cty_bar.hide()
        prow.addWidget(self.cty_bar, 1)
        self.cty_stop = QPushButton(tr("Detener"))
        _theme.set_class(self.cty_stop, "secondary")
        self.cty_stop.clicked.connect(self._sgm_request_stop)
        self.cty_stop.hide()
        prow.addWidget(self.cty_stop)
        lay.addLayout(prow)
        self.cty_status = QLabel()
        self.cty_status.setWordWrap(True)
        self.cty_status.setStyleSheet("color: %s;" % MUTED)
        lay.addWidget(self.cty_status)
        self.cty_out = QTextBrowser()
        self.cty_out.setOpenLinks(False)
        self.cty_out.anchorClicked.connect(lambda url: self._open(url.toLocalFile() if url.isLocalFile()
                                                                   else url.toString()))
        _fit_summary(self.cty_out)
        lay.addWidget(self.cty_out)
        lay.addStretch(1)
        self._cty_info()
        return page

    def _cty_key(self):
        return self.cty.currentData()

    def _cty_info(self, *_a):
        from ..core import countries as C
        self.cty_import.setVisible(self._cty_key() == "cr")
        c = C.COUNTRIES[self._cty_key()]
        themes = ", ".join(C.THEMES[k][0].lower() for k in C.ORDER if k in c["themes"])
        scale = c.get("scale") or ""
        txt = tr("Escala: %s. Temas: %s.") % (scale or tr("según la hoja"), themes)
        if self._cty_key() == "gt":
            txt += " " + tr("Curvas 1:250 000 y sólo ríos grandes. El índice es 1:50 000.")
        if c.get("slow"):
            txt += " " + tr("Su servidor a veces es muy lento.")
        txt += " <a href='%s'>%s</a>" % (c["web"], html.escape(tr("Sitio de la institución")))
        self.cty_about.setText(_theme.links(txt, T))
        self.cty_codes.setPlaceholderText(tr("Claves de %s, p. ej. %s") % (c["unit"], c["example"]))

    def _cty_folder(self):
        from ..core import countries as C, settings
        root = settings.download_dir()
        if not root:
            self.cty_status.setText(tr("Todavía no eliges la carpeta de descargas."))
            return
        folder = os.path.join(root, C.COUNTRIES[self._cty_key()]["folder"])
        self._open(folder if os.path.isdir(folder) else root)

    def _cty_list(self):
        if self.qtools is None:
            self.cty_status.setText(tr("Abre Owen primero (el botón del búho) y vuelve a intentarlo."))
            return
        from ..core import countries as C
        res = self.qtools.registry.get("list_country_downloads").func(country=C.COUNTRIES[self._cty_key()]["name"])
        self.cty_out.setHtml(_md_html(res["message"]))

    def _cty_import(self):
        if self._busy or self._cty_key() != "cr":
            return
        from qgis.PyQt.QtWidgets import QInputDialog, QFileDialog, QMessageBox
        from ..core import settings, countries as C
        from ..tools.local_sheet_index import open_guide, import_guide
        from ..tools.source_tools import ask_download_dir
        if not ask_download_dir(self):
            return
        root = settings.download_dir()
        title = tr("Importar guía 1:50 000")
        path, _ = QFileDialog.getOpenFileName(self, title, "", "IGN (*.shp *.geojson *.json *.gpkg)")
        if not path:
            return
        try:
            layer = open_guide(path)
            fields = layer.fields().names()
            field, ok = QInputDialog.getItem(self, title, tr("Columna con la clave de hoja"), fields, 0, False)
            if not ok:
                return
            buttons = getattr(QMessageBox, "StandardButton", QMessageBox)
            if os.path.exists(C.index_cache(root, "cr", "1:50 000")) and QMessageBox.question(
                    self, title, tr("¿Reemplazar la copia local del índice de Costa Rica?"),
                    buttons.Yes | buttons.No, buttons.No) != buttons.Yes:
                return
            import_guide(root, layer, field)
        except Exception as exc:
            self.cty_status.setText(tr("No se pudo completar."))
            self.cty_out.setPlainText(str(exc))
            return
        self._cty_index()

    def _cty_index(self):
        if self._busy:
            return
        if self.qtools is None:
            self.cty_status.setText(tr("Abre Owen primero (el botón del búho) y vuelve a intentarlo."))
            return
        from ..core import countries as C
        from ..tools.source_tools import ask_download_dir
        if not ask_download_dir(self):
            return
        self._busy = True
        self.cty_idx.setEnabled(False)
        self.cty_status.setText(tr("Bajo el índice; la primera vez tarda un poco…"))
        try:
            res = self.qtools.registry.get("show_country_index").func(country=C.COUNTRIES[self._cty_key()]["name"])
            self.cty_out.setHtml(_md_html(res["message"]))
            self.cty_status.setText("")
        except Exception as exc:  # noqa: BLE001
            self.cty_out.setHtml(_md_html(str(exc)))
            self.cty_status.setText(tr("No se pudo completar."))
        finally:
            self._busy = False
            self.cty_idx.setEnabled(True)

    def _cty_download(self):
        if self._busy:
            return
        from ..core import countries as C
        from ..tools import background
        from ..tools.source_tools import ask_download_dir
        from ..tools.country_tools import find_index_layers
        key = self._cty_key()
        text = self.cty_codes.text()
        codes = C.codes_in(key, text if key != "co" else "plancha " + text)
        if not codes and not text.strip() and any(l.selectedFeatureCount() for l in find_index_layers(key)):
            codes = None                       # las seleccionadas en el índice
        elif not codes:
            self.cty_status.setText(tr("Escribe claves como %s.") % C.COUNTRIES[key]["example"])
            return
        if self.qtools is None:
            self.cty_status.setText(tr("Abre Owen primero (el botón del búho) y vuelve a intentarlo."))
            return
        if not ask_download_dir(self):
            return
        self._busy = True
        self.cty_btn.setEnabled(False)
        self.cty_bar.setValue(0)
        self.cty_bar.show()
        self.cty_stop.show()
        background.reset_cancel()
        old = getattr(background, "_listener", None)

        def listen(pct, msg):
            self.cty_bar.setValue(int(max(0, min(100, pct))))
            if msg:
                self.cty_status.setText(msg)
            if old is not None:
                try:
                    old(pct, msg)
                except Exception:  # noqa: BLE001
                    pass
        background.set_progress_listener(listen)
        try:
            res = self.qtools.registry.get("download_country_sheets").func(country=C.COUNTRIES[key]["name"],
                                                                           codes=codes)
            self.cty_out.setHtml(_md_html(res["message"]))
            self.cty_status.setText(tr("Listo: %d hoja(s) en %s") % (len(res["sheets"]), res["folder"]))
        except Exception as exc:  # noqa: BLE001
            self.cty_out.setHtml(_md_html(str(exc)))
            self.cty_status.setText(tr("No se pudo completar."))
        finally:
            background.set_progress_listener(old)
            background.reset_cancel()
            self._busy = False
            self.cty_btn.setEnabled(True)
            self.cty_bar.hide()
            self.cty_stop.hide()

