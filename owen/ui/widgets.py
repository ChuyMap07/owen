"""Piezas de la interfaz de Owen que Qt no trae: menú lateral con logo y dos renglones, interruptor, tarjeta de
opciones y botones de sugerencia. Todas toman los colores de ui/theme.py."""

from qgis.PyQt.QtCore import QRect, QRectF, QSize, Qt
from qgis.PyQt.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPen
from qgis.PyQt.QtWidgets import (QAbstractSpinBox, QCheckBox, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                                 QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from . import theme

_ROLE = int(getattr(Qt, "ItemDataRole", Qt).UserRole)
SECTION = _ROLE + 41        # título de grupo que se dibuja encima del elemento
PICTURE = _ROLE + 42        # QPixmap a la izquierda (se dibuja tal cual, sin el tinte de la selección)
_STATE = getattr(QStyle, "StateFlag", QStyle)
_ALIGN = getattr(Qt, "AlignmentFlag", Qt)
_ELIDE = getattr(Qt, "TextElideMode", Qt).ElideRight
_HINT = getattr(QPainter, "RenderHint", QPainter)
_NO_PEN = getattr(Qt, "PenStyle", Qt).NoPen
_HAND = getattr(Qt, "CursorShape", Qt).PointingHandCursor
_POLICY = getattr(QSizePolicy, "Policy", QSizePolicy)
_WEIGHT = getattr(QFont, "Weight", QFont)


def _font(base, px, bold=False):
    f = QFont(base)
    f.setPixelSize(px)
    f.setWeight(_WEIGHT.DemiBold if bold else _WEIGHT.Normal)
    return f


class NavDelegate(QStyledItemDelegate):
    """Elemento del menú lateral. El texto puede llevar un segundo renglón («nombre\\ndescripción») en gris; el
    elegido se marca con un fondo suave y una barra verde a la izquierda."""

    def __init__(self, t, height=38, parent=None):
        super().__init__(parent)
        self.t = t
        self.height = height

    def sizeHint(self, option, index):  # noqa: N802
        return QSize(120, self.height + (28 if index.data(SECTION) else 0))

    def paint(self, p, option, index):
        t = self.t
        r = QRect(option.rect)
        p.save()
        p.setRenderHint(_HINT.Antialiasing, True)
        section = index.data(SECTION)
        if section:
            p.setFont(_font(option.font, 11, True))
            p.setPen(QColor(t["text_secondary"]))
            p.drawText(QRect(r.left() + 12, r.top(), r.width() - 14, 24), _ALIGN.AlignLeft | _ALIGN.AlignVCenter,
                       section)
            r.setTop(r.top() + 28)
        r.adjust(0, 1, 0, -1)
        chosen = bool(option.state & _STATE.State_Selected)
        hover = bool(option.state & _STATE.State_MouseOver)
        p.setPen(_NO_PEN)
        if chosen or hover:
            p.setBrush(QColor(t["accent_soft"] if chosen else t["bg_elevated"]))
            p.drawRoundedRect(QRectF(r), 8, 8)
        if chosen:
            p.setBrush(QColor(t["accent"]))
            p.drawRoundedRect(QRectF(r.left(), r.top() + 8, 3, r.height() - 16), 1.5, 1.5)
        x = r.left() + 12
        pix = index.data(PICTURE)
        icon = None if pix is not None else index.data(int(getattr(Qt, "ItemDataRole", Qt).DecorationRole))
        if pix is not None:
            ratio = pix.devicePixelRatio()
            w, h = pix.width() / ratio, pix.height() / ratio
            p.setRenderHint(_HINT.SmoothPixmapTransform, True)
            p.drawPixmap(QRectF(x, r.top() + (r.height() - h) / 2.0, w, h), pix, QRectF(pix.rect()))
            x += int(w) + 12
        elif icon is not None:
            side = option.decorationSize.width()
            icon.paint(p, QRect(x, r.top() + (r.height() - side) // 2, side, side))
            x += side + 10
        name, _, tag = str(index.data() or "").partition("\n")
        width = r.right() - x - 6
        ink = t["accent_text"] if chosen else t["text_primary"]
        big, small = _font(option.font, 13, bool(tag) or chosen), _font(option.font, 11)
        hb, hs = QFontMetrics(big).height(), QFontMetrics(small).height()
        y = r.top() + (r.height() - hb - (hs + 1 if tag else 0)) // 2
        p.setFont(big)
        p.setPen(QColor(ink))
        p.drawText(QRect(x, y, width, hb), _ALIGN.AlignLeft | _ALIGN.AlignVCenter,
                   QFontMetrics(big).elidedText(name.strip(), _ELIDE, width))
        if tag:
            p.setFont(small)
            p.setPen(QColor(t["text_secondary"]))
            p.drawText(QRect(x, y + hb + 1, width, hs), _ALIGN.AlignLeft | _ALIGN.AlignVCenter,
                       QFontMetrics(small).elidedText(tag.strip(), _ELIDE, width))
        p.restore()


def style_nav(nav, t, height=38):
    """Aplica el aspecto de menú lateral a un QListWidget."""
    nav.setObjectName("owenNav")
    nav.setFrameShape(getattr(QFrame, "Shape", QFrame).NoFrame)
    nav.setHorizontalScrollBarPolicy(getattr(Qt, "ScrollBarPolicy", Qt).ScrollBarAlwaysOff)
    nav.setMouseTracking(True)
    nav.setItemDelegate(NavDelegate(t, height, nav))
    return nav


class DialogHead(QWidget):
    """Encabezado de una ventana: icono sobre un cuadro suave, título y una línea que dice para qué sirve."""

    def __init__(self, t, icon, title, hint="", parent=None):
        super().__init__(parent)
        self.setSizePolicy(_POLICY.Preferred, _POLICY.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 4)
        row.setSpacing(12)
        tile = QLabel()
        tile.setFixedSize(42, 42)
        tile.setAlignment(_ALIGN.AlignCenter)
        if callable(icon):              # un creador de ui/icons.py; si no, un QIcon ya hecho
            tile.setStyleSheet("background: %s; border-radius: 10px;" % t["accent_soft"])
            tile.setPixmap(icon(t["accent_text"], 22).pixmap(22, 22))
        else:
            tile.setPixmap(icon.pixmap(42, 42))
        row.addWidget(tile, 0, _ALIGN.AlignTop)
        words = QVBoxLayout()
        words.setSpacing(2)
        self.title, self.hint = QLabel(title), QLabel(hint)
        self.title.setStyleSheet("font-size: 18px; font-weight: 600;")
        self.hint.setStyleSheet(theme.muted(t, 12))
        self.hint.setVisible(bool(hint))
        words.addStretch(1)
        for label in (self.title, self.hint):
            label.setTextFormat(getattr(Qt, "TextFormat", Qt).PlainText)
            label.setWordWrap(True)
            words.addWidget(label)
        words.addStretch(1)
        row.addLayout(words, 1)


def finish(dialog, t, buttons=()):
    """Detalles que la hoja de estilos no alcanza: margen de los campos numéricos e iconos de los botones."""
    for spin in dialog.findChildren(QAbstractSpinBox):
        spin.lineEdit().setTextMargins(8, 0, 0, 0)
    for button, maker in buttons:
        if button.property("class") == "primary":
            icon = maker(t["on_accent"], 15)
            icon.addPixmap(maker(t["text_muted"], 15).pixmap(15, 15), getattr(QIcon, "Mode", QIcon).Disabled)
            button.setIcon(icon)
            button.setIconSize(QSize(15, 15))
        else:
            theme.outline(button, maker, t)


class Switch(QCheckBox):
    """Interruptor: un QCheckBox (mismo comportamiento y teclado) dibujado como palanca."""

    def __init__(self, t, name="", parent=None):
        super().__init__(parent)
        self.t = t
        self.setAccessibleName(name)
        self.setCursor(_HAND)
        self.setFixedSize(38, 22)

    def sizeHint(self):  # noqa: N802
        return QSize(38, 22)

    def hitButton(self, pos):  # noqa: N802
        return self.rect().contains(pos)

    def paintEvent(self, _event):  # noqa: N802
        t, on = self.t, self.isChecked()
        p = QPainter(self)
        p.setRenderHint(_HINT.Antialiasing, True)
        track = QRectF(1.5, 1.5, 35, 19)
        p.setPen(QPen(QColor(t["text_primary"] if self.hasFocus() else t["accent"] if on else t["border_strong"]), 1.2))
        p.setBrush(QColor(t["accent"] if on else t["bg_field"]))
        p.setOpacity(1.0 if self.isEnabled() else 0.45)
        p.drawRoundedRect(track, 9.5, 9.5)
        p.setPen(_NO_PEN)
        p.setBrush(QColor(t["on_accent"] if on and t["dark"] else "#ffffff" if on else t["text_secondary"]))
        p.drawEllipse(QRectF(21 if on else 5, 4.5, 13, 13))
        p.end()


class _OptionRow(QWidget):
    """Renglón de una tarjeta: título, explicación y control a la derecha. Un clic en el texto también lo cambia."""

    def __init__(self, t, title, hint, control):
        super().__init__()
        self.control = control
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(14)
        words = QVBoxLayout()
        words.setSpacing(2)
        head = QLabel(title)
        head.setWordWrap(True)
        head.setStyleSheet("font-weight: 600; font-size: 13px;")
        words.addWidget(head)
        if hint:
            sub = QLabel(hint)
            sub.setWordWrap(True)
            sub.setStyleSheet(theme.muted(t, 11))
            words.addWidget(sub)
        row.addLayout(words, 1)
        row.addWidget(control, 0, _ALIGN.AlignVCenter)
        if isinstance(control, QCheckBox):
            self.setCursor(_HAND)

    def mouseReleaseEvent(self, event):  # noqa: N802
        if isinstance(self.control, QCheckBox) and self.control.isEnabled():
            self.control.toggle()
        super().mouseReleaseEvent(event)


class OptionCard(QFrame):
    """Tarjeta con varias opciones separadas por una línea fina."""

    def __init__(self, t, parent=None):
        super().__init__(parent)
        self.t = t
        self.setProperty("class", "card")
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 2, 0, 2)
        self.box.setSpacing(0)

    def add(self, title, hint, control):
        if self.box.count():
            line = QFrame()
            line.setProperty("class", "divider")
            holder = QHBoxLayout()
            holder.setContentsMargins(14, 0, 14, 0)
            holder.addWidget(line)
            self.box.addLayout(holder)
        self.box.addWidget(_OptionRow(self.t, title, hint, control))
        return control

    def switch(self, title, hint):
        return self.add(title, hint, Switch(self.t, title))


class PromptCard(QPushButton):
    """Sugerencia rápida: icono y etiqueta corta (hasta dos renglones). La petición completa va en el tooltip."""

    def __init__(self, t, icon_maker, label, prompt, parent=None):
        super().__init__(parent)
        self.setObjectName("promptCard")
        self.setCursor(_HAND)
        self.setToolTip(prompt)
        self.setAccessibleName(prompt)
        self.setSizePolicy(_POLICY.Ignored, _POLICY.Fixed)
        self.setFixedHeight(48)
        row = QHBoxLayout(self)
        row.setContentsMargins(11, 4, 8, 4)
        row.setSpacing(9)
        picture = QLabel()
        picture.setPixmap(icon_maker(t["accent_text"], 18).pixmap(18, 18))
        text = QLabel(label)
        text.setWordWrap(True)
        text.setStyleSheet("font-size: 12px;")
        row.addWidget(picture)
        row.addWidget(text, 1)
        for w in (picture, text):
            w.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_TransparentForMouseEvents)
