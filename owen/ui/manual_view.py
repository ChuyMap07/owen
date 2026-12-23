"""Manual de Owen dentro de QGIS: temas en tarjetas, buscador, lector y PDF. Se usa en Configuración › Manual y en su
propia ventana (Complementos › Owen › Manual de Owen). El contenido está en resources/manual y lo prepara core/manual.py."""
import html
import os
import re

from qgis.PyQt.QtCore import Qt, QTimer, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QImageReader, QPainter, QPixmap, QTextDocument
from qgis.PyQt.QtWidgets import (QApplication, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                                 QPushButton, QScrollArea, QSizePolicy, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget)

from ..core import manual
from ..core.i18n import lang as current, tr
from . import icons, theme

_ALIGN = getattr(Qt, "AlignmentFlag", Qt)
_ATTR = getattr(Qt, "WidgetAttribute", Qt)
_HAND = getattr(Qt, "CursorShape", Qt).PointingHandCursor
_POLICY = getattr(QSizePolicy, "Policy", QSizePolicy)
_NO_FRAME = getattr(QFrame, "Shape", QFrame).NoFrame
_IMAGE = 2                    # QTextDocument.ImageResource
MAX_IMAGE = 520


def auto():
    """Lo que el manual toma del complemento: nombres de las funciones y modos del chat."""
    from ..core.modes import MODES
    from .chat_view import STEP_LABELS
    return {"labels": {k: tr(v) for k, v in STEP_LABELS.items()},
            "modes": [(m["label"], m["card"]) for m in MODES.values()]}


def picture(path, room=MAX_IMAGE):
    """(ruta completa, ancho en pantalla). Las capturas están al doble de su tamaño."""
    full = os.path.join(manual.FOLDER, path)
    size = QImageReader(full).size()
    return (full, max(80, min(size.width() // 2, room))) if size.isValid() else None


def last_request():
    """Última petición del manual que se puso en el chat (para no pisar lo que escriba el usuario)."""
    return _LAST["text"]


_LAST = {"text": ""}


def put_in_chat(text):
    """Pone la petición en la caja del chat, sin enviarla. Devuelve False si había un borrador: entonces se copia."""
    from qgis.utils import plugins
    QApplication.clipboard().setText(text)
    try:
        surface = plugins["owen"].main
        dock = surface.ensure_dock()
        draft = dock.input.toPlainText().strip()
        if draft and draft != _LAST["text"]:
            return False
        dock.input.setPlainText(text)
        _LAST["text"] = text
        surface.toggle(True)
        return True
    except Exception:  # noqa: BLE001 - sin panel queda copiada
        return False


class _Page(QTextBrowser):
    """Lector: las imágenes se reducen a la resolución real de la pantalla, para que no se vean borrosas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setOpenLinks(False)
        self.setFrameShape(_NO_FRAME)
        self.widths = {}

    def loadResource(self, kind, url):  # noqa: N802
        path = url.toLocalFile() or url.toString()
        if int(getattr(kind, "value", kind)) == _IMAGE and path in self.widths:
            ratio = self.devicePixelRatioF()
            pix = QPixmap(path)
            smooth = getattr(Qt, "TransformationMode", Qt).SmoothTransformation
            return pix.scaledToWidth(min(pix.width(), int(self.widths[path] * ratio)), smooth)
        return super().loadResource(kind, url)


class ChapterCard(QPushButton):
    """Tarjeta de un tema: icono, título y de qué trata."""

    def __init__(self, t, chapter, parent=None):
        super().__init__(parent)
        theme.set_class(self, "row")
        self.setCursor(_HAND)
        self.setAccessibleName(chapter["title"])
        self.setToolTip(chapter["summary"])
        self.setSizePolicy(_POLICY.Ignored, _POLICY.Fixed)
        self.setStyleSheet("QPushButton { min-height: 70px; max-height: 70px; }")    # caben dos renglones de resumen
        row = QHBoxLayout(self)
        row.setContentsMargins(11, 6, 10, 6)
        row.setSpacing(11)
        tile = QLabel()
        tile.setFixedSize(34, 34)
        tile.setAlignment(_ALIGN.AlignCenter)
        tile.setStyleSheet("background: %s; border-radius: 8px;" % t["accent_soft"])
        tile.setPixmap(getattr(icons, chapter["icon"] + "_icon", icons.help_icon)(t["accent_text"], 18).pixmap(18, 18))
        words = QLabel("<span style='font-size:13px; font-weight:600; color:%s'>%s</span><br>"
                       "<span style='font-size:11px; color:%s'>%s</span>" % (
                           t["text_primary"], html.escape(chapter["title"]), t["text_secondary"],
                           html.escape(chapter["summary"])))
        words.setWordWrap(True)
        words.setStyleSheet("background: transparent;")
        row.addWidget(tile)
        row.addWidget(words, 1)
        for w in (tile, words):
            w.setAttribute(_ATTR.WA_TransparentForMouseEvents)


class ManualView(QWidget):
    """Buscador arriba y, debajo, los temas, los resultados o el capítulo abierto."""

    def __init__(self, t, on_window=None, parent=None):
        super().__init__(parent)
        self.t = t
        self.auto = auto()
        self.current = None
        self.note_text = tr("Pasé la petición al chat. Revísala y envíala con Enter.")
        self.setMinimumHeight(380)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.find = QLineEdit()
        self.find.setPlaceholderText(tr("Buscar en el manual…"))
        self.find.setClearButtonEnabled(True)
        self.find.addAction(icons.search_icon(t["text_secondary"], 16),
                            getattr(QLineEdit, "ActionPosition", QLineEdit).LeadingPosition)
        self.find.textChanged.connect(lambda _t: self._wait.start())
        self.find.returnPressed.connect(self._search)
        bar.addWidget(self.find, 1)
        self.b_pdf = QPushButton(tr("Guardar en PDF"))
        self.b_pdf.setAutoDefault(False)
        self.b_pdf.clicked.connect(lambda: self.save_pdf())
        theme.outline(self.b_pdf, icons.download_icon, t)
        bar.addWidget(self.b_pdf)
        if on_window is not None:
            self.b_window = QPushButton(tr("Abrir aparte"))
            self.b_window.setAutoDefault(False)
            self.b_window.setToolTip(tr("Cierra Configuración y abre el manual en su propia ventana, para leerlo mientras "
                                        "trabajas en el mapa."))
            self.b_window.clicked.connect(on_window)
            theme.outline(self.b_window, icons.arrow_up_right_icon, t)
            bar.addWidget(self.b_window)
        lay.addLayout(bar)
        if current() != "es":
            only = QLabel(tr("Por ahora el manual está en español. En el chat puedes escribir en tu idioma."))
            only.setWordWrap(True)
            only.setStyleSheet(theme.muted(t, 11))
            lay.addWidget(only)

        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)
        self.stack.addWidget(self._home())
        self.stack.addWidget(self._reader())
        self.toast = QLabel()
        self.toast.setWordWrap(True)
        self.toast.setStyleSheet("background: %s; color: %s; border-radius: 8px; padding: 8px 12px;" % (
            t["accent_soft"], t["accent_text"]))
        self.toast.hide()
        lay.addWidget(self.toast)
        self._wait = QTimer(self)
        self._wait.setSingleShot(True)
        self._wait.setInterval(180)
        self._wait.timeout.connect(self._search)
        self._hide = QTimer(self)
        self._hide.setSingleShot(True)
        self._hide.timeout.connect(self.toast.hide)

    # ------------------------------------------------------------------ partes
    def _home(self):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(_NO_FRAME)
        area.setHorizontalScrollBarPolicy(getattr(Qt, "ScrollBarPolicy", Qt).ScrollBarAlwaysOff)
        box = QWidget()
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 0, 8, 8)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        row = 0
        self.cards = {}
        for group, items in manual.groups():
            head = QLabel(group)
            head.setStyleSheet("color: %s; font-size: 12px; font-weight: 600;" % self.t["text_secondary"])
            head.setContentsMargins(0, 8 if row else 0, 0, 0)
            grid.addWidget(head, row, 0, 1, 2)
            row += 1
            for i, ch in enumerate(items):
                card = ChapterCard(self.t, ch)
                card.setAutoDefault(False)
                card.clicked.connect(lambda _=False, k=ch["id"]: self.open_chapter(k))
                self.cards[ch["id"]] = card
                grid.addWidget(card, row + i // 2, i % 2)
            row += (len(items) + 1) // 2
        grid.setRowStretch(row, 1)
        area.setWidget(box)
        self.home = area
        return area

    def _reader(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        top = QHBoxLayout()
        self.b_home = self._flat(tr("Todos los temas"), icons.list_icon, self.go_home)
        self.b_prev = self._flat(tr("Anterior"), None, lambda: self._step(-1))
        self.b_next = self._flat(tr("Siguiente"), None, lambda: self._step(1))
        top.addWidget(self.b_home)
        top.addStretch(1)
        top.addWidget(self.b_prev)
        top.addWidget(self.b_next)
        lay.addLayout(top)
        self.text = _Page()
        self.text.setStyleSheet("QTextBrowser { background: %s; color: %s; border: 1px solid %s; border-radius: 8px; "
                                "padding: 6px 12px; font-size: 13px; }" % (
                                    self.t["bg_surface"], self.t["text_primary"], self.t["border_subtle"]))
        self.text.anchorClicked.connect(self._clicked)
        lay.addWidget(self.text, 1)
        return page

    def _flat(self, name, maker, slot):
        b = QPushButton(name)
        b.setCursor(_HAND)
        b.setAutoDefault(False)
        theme.outline(b, maker, self.t)
        b.clicked.connect(lambda _=False: slot())
        return b

    # ------------------------------------------------------------------ moverse
    def go_home(self):
        self.current = None
        self._wait.stop()
        self.find.blockSignals(True)
        self.find.clear()
        self.find.blockSignals(False)
        self.stack.setCurrentIndex(0)

    def _show(self, content):
        self.text.setHtml("<html><body>%s</body></html>" % content)
        self.stack.setCurrentIndex(1)

    def _picture(self, path):
        pic = picture(path, max(240, min(MAX_IMAGE, self.text.viewport().width() - 40)))
        if pic:
            self.text.widths[pic[0]] = pic[1]
        return pic

    def open_chapter(self, key, section=""):
        ch = manual.chapter(key)
        if ch is None:
            return False
        self.current = key
        self.stack.setCurrentIndex(1)
        body = manual.to_html(manual.expand(ch["body"], **self.auto), self.t, self._picture)
        self._show("<h1 style='font-size:21px; margin-bottom:0'>%s</h1><p style='color:%s; margin-top:2px'>%s</p>%s" % (
            html.escape(ch["title"]), self.t["text_secondary"], html.escape(ch["summary"]), body))
        order = [c["id"] for c in manual.chapters()]
        at = order.index(key)
        for b, i in ((self.b_prev, at - 1), (self.b_next, at + 1)):
            b.setVisible(0 <= i < len(order))
            b.setToolTip(manual.chapters()[i]["title"] if 0 <= i < len(order) else "")
        if section:
            self.text.scrollToAnchor(manual.anchor(section))
        return True

    def _step(self, by):
        order = [c["id"] for c in manual.chapters()]
        if self.current in order:
            self.open_chapter(order[max(0, min(len(order) - 1, order.index(self.current) + by))])

    def _search(self):
        self._wait.stop()
        query = self.find.text().strip()
        if len(query) < 2:
            if not self.current:
                self.go_home()
            return
        self.current = None
        rows = manual.search(query, **self.auto)
        for b in (self.b_prev, self.b_next):
            b.hide()
        words = [w for w in re.split(r"\W+", manual.plain(query)) if len(w) > 1]

        def mark(text):
            flat, spots = manual.plain(text), []
            for w in words:
                spots += [(m.start(), m.end()) for m in re.finditer(re.escape(w), flat)]
            out, at = "", 0
            for a, b in sorted(spots):
                if a >= at:
                    out += html.escape(text[at:a]) + "<b style='color:%s'>%s</b>" % (self.t["accent_text"],
                                                                                   html.escape(text[a:b]))
                    at = b
            return out + html.escape(text[at:])
        if not rows:
            return self._show("<h2 style='font-size:16px'>%s</h2><p style='color:%s'>%s</p>" % (
                html.escape(tr("No encontré «%s» en el manual.") % query), self.t["text_secondary"],
                html.escape(tr("Prueba con otra palabra, o pregúntaselo a Owen en el chat."))))
        self._show("".join(
            "<p style='margin-top:12px; margin-bottom:2px'><a href='ir:%s#%s' style='color:%s; text-decoration:none'>"
            "<b>%s</b></a></p><p style='margin-top:0; color:%s; font-size:12px'>%s</p>" % (
                r["chapter"], manual.anchor(r["section"]), self.t["accent_text"],
                html.escape(r["title"] + (" › " + r["section"] if r["section"] else "")), self.t["text_secondary"],
                mark(r["snippet"])) for r in rows))

    def _clicked(self, url):
        link = bytes(url.toEncoded()).decode("ascii")
        request = manual.request_of(link)
        if request:
            done = put_in_chat(request)
            return self.say(self.note_text if done else
                            tr("Copié la petición: pégala en el chat (ahí tienes algo escrito y no lo borré)."))
        target = re.match(r"(?:ir:)?([\w-]+?)(?:\.md)?(?:#(.*))?$", link)
        if target and manual.chapter(target.group(1)):
            return self.open_chapter(target.group(1), target.group(2) or "")
        if link.startswith("https://"):
            QDesktopServices.openUrl(url)

    def say(self, text):
        self.toast.setText(text)
        self.toast.show()
        self._hide.start(6000)

    # ------------------------------------------------------------------ PDF
    def save_pdf(self, path=None):
        if not path:
            from ..core import settings
            start = os.path.join(settings.download_dir() or os.path.expanduser("~"), "Manual de Owen.pdf")
            path = QFileDialog.getSaveFileName(self, tr("Guardar el manual en PDF"), start, "PDF (*.pdf)")[0]
            if not path:
                return ""
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        QApplication.setOverrideCursor(getattr(Qt, "CursorShape", Qt).WaitCursor)
        try:
            write_pdf(path, self.auto)
        except (OSError, RuntimeError):
            path = ""
        finally:
            QApplication.restoreOverrideCursor()
        if not path:
            self.say(tr("No pude guardar el PDF. Si está abierto en otro programa, ciérralo y vuelve a intentarlo."))
            return ""
        self.say(tr("Manual guardado: %s") % os.path.basename(path))
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        return path


def _lonely_titles(doc, height):
    """Orden (0, 1, 2…) del primer título de cada capítulo que quedaría al final de una página, sin su texto."""
    found, chapter_done, number = set(), False, -1
    block, place = doc.begin(), doc.documentLayout().blockBoundingRect
    while block.isValid():
        level, following = block.blockFormat().headingLevel(), block.next()
        if level == 1:
            chapter_done = False
        elif level == 2:
            number += 1
            top = place(block).top()
            after = place(following)
            # una imagen no se parte: cuenta entera; de lo demás bastan un par de renglones
            end = after.bottom() - 5 if "\ufffc" in following.text() else after.top() + 45
            if not chapter_done and following.isValid() and int(top // height) != int(end // height):
                found.add(number)
                chapter_done = True         # al moverlo cambia lo que sigue: se vuelve a medir
        block = following
    return found


def write_pdf(path, extra=None):
    """Manual completo en PDF tamaño carta, con índice y número de página."""
    from qgis.PyQt.QtCore import QMarginsF, QRectF, QSizeF
    from qgis.PyQt.QtGui import QAbstractTextDocumentLayout, QColor, QFont, QPageLayout, QPageSize, QPalette, QPdfWriter, QTextOption
    from .setup_dialog import _version
    folder = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(folder):
        raise OSError(folder)
    with open(path, "ab"):              # si está abierto en otro programa, Windows lo dice aquí
        pass
    writer = QPdfWriter(path)
    writer.setTitle("Manual de Owen")
    writer.setPageSize(QPageSize(getattr(QPageSize, "PageSizeId", QPageSize).Letter))
    writer.setResolution(96)
    writer.setPageMargins(QMarginsF(20, 18, 20, 16), getattr(QPageLayout, "Unit", QPageLayout).Millimeter)
    width, height, foot = writer.width(), writer.height(), 26
    doc = QTextDocument()
    doc.setDefaultFont(QFont(QApplication.font().family(), 10))
    doc.setDocumentMargin(0)
    version = re.sub(r"[^\d.]", "", _version()) or _version()
    pieces = manual.book(theme.LIGHT, version, picture, **(extra or auto())).split("<h2 style='")
    breaks = set()
    for _ in range(8):
        doc.setHtml("<h2 style='".join([pieces[0]] + [("page-break-before:always; " if i in breaks else "") + part
                                                    for i, part in enumerate(pieces[1:])]))
        doc.setPageSize(QSizeF(width, height - foot))
        more = _lonely_titles(doc, height - foot) - breaks
        if not more:
            break
        breaks |= more
    p = QPainter(writer)
    if not p.isActive():
        raise RuntimeError("pdf")
    ctx = QAbstractTextDocumentLayout.PaintContext()
    ctx.palette.setColor(getattr(QPalette, "ColorRole", QPalette).Text, QColor(theme.LIGHT["text_primary"]))
    small = QFont(QApplication.font().family(), 8)
    corner = QTextOption(_ALIGN.AlignRight | _ALIGN.AlignBottom)
    for i in range(doc.pageCount()):
        if i:
            writer.newPage()
        area = QRectF(0, i * (height - foot), width, height - foot)
        p.save()
        p.translate(0, -area.top())
        p.setClipRect(area)
        ctx.clip = area
        doc.documentLayout().draw(p, ctx)
        p.restore()
        p.setFont(small)
        p.setPen(QColor(theme.LIGHT["text_secondary"]))
        p.drawText(QRectF(0, height - foot, width, foot), str(i + 1), corner)
    p.end()


class ManualDialog(QDialog):
    """El manual en su propia ventana: no bloquea el mapa ni el chat."""

    def __init__(self, parent=None):
        super().__init__(parent)
        from .widgets import DialogHead
        t = theme.tokens(self)
        self.setWindowTitle(tr("Owen — manual"))
        theme.dress(self, t, "OwenManualDialog")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)
        lay.addWidget(DialogHead(t, icons.manual_icon, tr("Manual de Owen"),
                                 tr("Pulsa una petición en verde para pasarla al chat.")))
        self.view = ManualView(t)
        lay.addWidget(self.view, 1)
        self.resize(760, 720)


_WINDOW = {"dialog": None}


def show_manual(chapter="", section=""):
    """Abre la ventana del manual, o trae al frente la que ya está abierta."""
    d = _WINDOW["dialog"]
    try:
        if d is not None and not d.isVisible():
            d.show()
    except RuntimeError:                # QGIS ya la destruyó
        d = None
    if d is None:
        from qgis.utils import iface
        d = _WINDOW["dialog"] = ManualDialog(iface.mainWindow() if iface else None)
        d.setModal(False)
        d.show()
    d.raise_()
    d.activateWindow()
    if chapter:
        d.view.open_chapter(chapter, section)
    return d


def close_manual():
    d, _WINDOW["dialog"] = _WINDOW["dialog"], None
    try:
        if d is not None:
            d.close()
            d.deleteLater()
    except RuntimeError:
        pass
