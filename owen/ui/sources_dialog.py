"""Ventana «Fuentes de datos» de Owen: información oficial que Owen puede bajar a tu computadora.

Diseño propio: a la izquierda las fuentes (por ahora INEGI) y a la derecha sus conjuntos de datos. Lo mismo se
puede pedir en el chat («descarga las cartas H13A11 y G14C15»).
"""

import html
import os

from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                                 QListWidgetItem, QProgressBar, QPushButton, QStackedWidget, QTextBrowser,
                                 QVBoxLayout, QWidget)

from ..core import settings
from ..core.i18n import tr

TEAL = "#0d9488"
SOURCES = [
    {"key": "inegi", "name": "INEGI", "tag": "México · cartografía oficial"},
]


def _no_frame():
    return getattr(QFrame, "NoFrame", None) or QFrame.Shape.NoFrame


LOGOS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "resources", "sources")


def _logo(key, text, height=34):
    """Logo original de la fuente sobre una tarjeta blanca (se ve igual en tema claro u oscuro); si no hay
    archivo, una insignia con el nombre."""
    from qgis.PyQt.QtGui import QIcon
    path = os.path.join(LOGOS, key + ".svg")
    lab = QLabel()
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    pix = QIcon(path).pixmap(int(height * 82 / 28.0), height) if os.path.isfile(path) else None
    if pix is not None and not pix.isNull():
        lab.setPixmap(pix)
        lab.setStyleSheet("background: white; border-radius: 10px; padding: 8px 12px;")
    else:
        lab.setText(text)
        lab.setFixedSize(46, 46)
        lab.setStyleSheet("background:%s; color:white; border-radius:10px; font-weight:bold; font-size:12px;" % TEAL)
    return lab


class SourcesDialog(QDialog):
    def __init__(self, qtools=None, parent=None):
        super().__init__(parent)
        self.qtools = qtools
        self._busy = False
        self._stop = False
        self.setWindowTitle(tr("Owen · Fuentes de datos"))
        self.setMinimumSize(720, 520)
        self._build()

    # ---------------------------------------------------------------- UI
    def _build(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        side = QWidget()
        side.setObjectName("owenSrcSide")
        side.setStyleSheet("#owenSrcSide { background: rgba(127,127,127,0.10); "
                           "border-right: 1px solid rgba(127,127,127,0.30); }")
        sv = QVBoxLayout(side)
        sv.setContentsMargins(10, 14, 10, 10)
        sv.addWidget(QLabel("<span style='font-size:15px'><b>%s</b></span>" % html.escape(tr("Fuentes de datos"))))
        hint = QLabel(tr("Información oficial que Owen descarga a tu computadora."))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray; font-size: 11px;")
        sv.addWidget(hint)
        sv.addSpacing(6)
        self.nav = QListWidget()
        self.nav.setFrameShape(_no_frame())
        self.nav.setFixedWidth(190)
        self.nav.setStyleSheet("QListWidget { background: transparent; border: none; font-size: 13px; outline: 0; }"
                               "QListWidget::item { padding: 8px 4px; border-radius: 6px; }"
                               "QListWidget::item:selected { background: %s; color: white; }"
                               "QListWidget::item:hover:!selected { background: palette(midlight); }" % TEAL)
        for s in SOURCES:
            it = QListWidgetItem("  %s\n  %s" % (s["name"], tr(s["tag"])))
            icon_path = os.path.join(LOGOS, s["key"] + "_icon.png")
            if os.path.isfile(icon_path):
                from qgis.PyQt.QtGui import QIcon
                it.setIcon(QIcon(icon_path))
            self.nav.addItem(it)
        sv.addWidget(self.nav, 1)
        soon = QLabel(tr("Más fuentes muy pronto."))
        soon.setStyleSheet("color: gray; font-size: 11px;")
        sv.addWidget(soon)
        outer.addWidget(side)
        self.pages = QStackedWidget()
        self.pages.addWidget(self._inegi_page())
        outer.addWidget(self.pages, 1)
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.nav.setCurrentRow(0)

    def _inegi_page(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(_logo("inegi", "INEGI"))
        title = QLabel("<span style='font-size:15px'><b>INEGI</b></span><br><span style='color:gray'>%s</span>"
                       % html.escape(tr("Instituto Nacional de Estadística y Geografía")))
        head.addWidget(title, 1)
        lay.addLayout(head)

        card = QFrame()
        card.setObjectName("owenSrcCard")
        card.setStyleSheet("#owenSrcCard { border: 1px solid rgba(127,127,127,0.35); border-radius: 10px; }")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Cartas topográficas 1:50 000 (vectoriales, SHP)"))))
        about = QLabel(tr("La edición más reciente en SHP de cada carta. Llega ya descomprimida a una carpeta con su "
                          "clave y con un LEEME_Owen.txt con las ligas de INEGI."))
        about.setWordWrap(True)
        about.setStyleSheet("color: gray;")
        cl.addWidget(about)
        row = QHBoxLayout()
        self.codes = QLineEdit()
        self.codes.setPlaceholderText(tr("Claves, p. ej. H13A11, G14C15"))
        self.codes.returnPressed.connect(self.download)
        row.addWidget(self.codes, 1)
        self.btn = QPushButton(tr("Descargar"))
        self.btn.setDefault(True)
        self.btn.clicked.connect(self.download)
        row.addWidget(self.btn)
        cl.addLayout(row)
        tools_row = QHBoxLayout()
        b_index = QPushButton(tr("Ver el índice en el mapa"))
        b_index.setToolTip(tr("Agrega el índice de cartas 1:50 000 con sus claves; las descargadas se ven rellenas."))
        b_index.clicked.connect(self._show_index)
        tools_row.addWidget(b_index)
        b_sel = QPushButton(tr("Usar las seleccionadas"))
        b_sel.setToolTip(tr("Pone las claves de las cartas que seleccionaste en el índice."))
        b_sel.clicked.connect(self._use_selected)
        tools_row.addWidget(b_sel)
        b_area = QPushButton(tr("Cartas de la capa activa"))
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
        tip.setStyleSheet("color: gray; font-size: 11px;")
        cl.addWidget(tip)
        lay.addWidget(card)

        frow = QHBoxLayout()
        self.folder = QLabel()
        self.folder.setWordWrap(True)
        frow.addWidget(self.folder, 1)
        change = QPushButton(tr("Cambiar…"))
        change.clicked.connect(self._change_folder)
        frow.addWidget(change)
        opener = QPushButton(tr("Abrir carpeta"))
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
        self.stop_btn.clicked.connect(self._request_stop)
        self.stop_btn.hide()
        prow.addWidget(self.stop_btn)
        lay.addLayout(prow)
        self.status = QLabel()
        self.status.setStyleSheet("color: gray;")
        lay.addWidget(self.status)
        self.out = QTextBrowser()
        self.out.setOpenLinks(False)
        self.out.anchorClicked.connect(lambda url: self._open(url.toLocalFile() if url.isLocalFile()
                                                               else url.toString()))
        lay.addWidget(self.out, 1)
        src = QLabel(tr("Fuente: INEGI. Respeta sus términos de libre uso de la información."))
        src.setStyleSheet("color: gray; font-size: 11px;")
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
                "📁 <a href='%s'>%s</a><br>"
                "🔗 <a href='%s'>%s</a> · <a href='%s'>%s</a></p>" % (
                    html.escape(c["code"]), html.escape(c["title"]), html.escape(tr("edición")),
                    html.escape(str(c["edition"])),
                    (" — " + html.escape(tr("ya estaba descargada"))) if c.get("already_downloaded") else "",
                    QUrl.fromLocalFile(folder).toString(), html.escape(folder),
                    html.escape(c["page_url"]), html.escape(tr("Ficha en INEGI")),
                    html.escape(c["download_url"]), html.escape(tr("Liga de descarga"))))
        for e in res.get("errors", []):
            parts.append("<p style='color:#c62828'>✗ <b>%s</b>: %s</p>" % (html.escape(e["code"]),
                                                                           html.escape(e["error"])))
        self.out.setHtml("".join(parts) or html.escape(res.get("message", "")))
        n = len(res.get("charts", []))
        self.status.setText(tr("Listo: %d carta(s) en %s") % (n, res.get("folder", "")))
