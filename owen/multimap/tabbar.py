# -*- coding: utf-8 -*-
"""Barra de pestanas con el aspecto de ArcGIS Pro y el verde de Owen (`ui/theme.py`).

* Pestanas planas y delgadas, con icono de mapa a la izquierda.
* La pestana activa va rellena con el acento de Owen.
* El boton de cerrar solo aparece en la pestana activa y en la que esta bajo el cursor.
* La barra se coloca pegada encima de la vista (lienzo de mapa u hoja de Layout), sin dock.
Los colores salen de la paleta de QGIS, asi que funciona en tema claro y oscuro.
"""
from qgis.PyQt.QtCore import QEvent, QObject, QPoint, QRectF, Qt, pyqtSignal
from qgis.PyQt.QtGui import QCursor, QIcon, QPalette
from qgis.PyQt.QtWidgets import QApplication, QTabBar, QToolButton

from ..core.i18n import tr
from ..ui import theme
from .common import qenum


def tab_icon(kind, colors):
    """Icono de una pestaña («map» o «layout»): en verde, y del color del texto cuando la pestaña es la activa."""
    return strip_icon(kind, colors["icon"], colors["on_accent"])


def style_colors(sample=None):
    """Colores de la barra. 'sample' es el color real del fondo de QGIS (lo fija el tema con
    hojas de estilo, asi que la paleta no sirve); sin muestra se deriva de la paleta."""
    exact = sample is not None and sample.isValid()
    win = sample if exact else QApplication.palette().color(qenum(QPalette, "ColorRole", "Window"))
    dark = win.lightness() < 128
    t = theme.DARK if dark else theme.LIGHT
    base = {"accent": t["accent"], "on_accent": t["on_accent"], "icon": t["accent_text"]}
    if dark:
        strip = win if exact else win.darker(125)
        return {
            **base, "strip": strip.name(),
            "hover": strip.lighter(125).name(), "press": strip.lighter(155).name(),
            "text": "#ffffff", "dim": "#b4b4b4",
        }
    strip = win if exact else win.darker(106)
    return {
        **base, "strip": strip.name(),
        "hover": strip.darker(108).name(), "press": strip.darker(118).name(),
        "text": "#1a1a1a", "dim": "#555555",
    }


def strip_stylesheet(c):
    return "#mmStrip { background: %s; }" % c["strip"]


def tabbar_stylesheet(c, h):
    d = dict(c, inner=max(h - 4, 12))
    return (
        "QTabBar { background: %(strip)s; border: none; }"
        "QTabBar::tab { background: %(strip)s; color: %(dim)s; border: none;"
        " padding: 2px 4px 2px 6px; min-height: %(inner)dpx; max-height: %(inner)dpx;"
        " margin: 0px; max-width: 220px; }"
        "QTabBar::tab:selected { background: %(accent)s; color: %(on_accent)s; }"
        "QTabBar::tab:hover:!selected { background: %(hover)s; color: %(text)s; }"
        "QTabBar QToolButton { background: %(strip)s; border: none; }"
    ) % d


def close_button_stylesheet(c, selected):
    d = dict(c, fg=c["on_accent"] if selected else c["dim"], over=c["on_accent"] if selected else c["text"],
             hov="rgba(255,255,255,70)" if selected else c["press"])
    return (
        "QToolButton { background: transparent; color: %(fg)s; border: none;"
        " border-radius: 2px; padding: 0px 2px; font-size: 8pt; }"
        "QToolButton:hover { background: %(hov)s; color: %(over)s; }"
    ) % d


def add_button_stylesheet(c):
    return (
        "QToolButton { background: transparent; color: %(dim)s; border: none;"
        " border-radius: 0px; padding: 0px; font-size: 11pt; }"
        "QToolButton:hover { background: %(hover)s; color: %(text)s; }"
        "QToolButton:pressed { background: %(press)s; }"
        "QToolButton::menu-indicator { image: none; width: 0px; }"
    ) % c


def icon_button_stylesheet(c):
    """Botones de icono de la barra: hover como "+", y fondo marcado cuando estan activos."""
    return (
        "QToolButton { background: transparent; color: %(text)s; border: none; border-radius: 2px;"
        " padding: 1px 3px 1px 3px; }"
        "QToolButton:hover { background: %(hover)s; }"
        "QToolButton:pressed, QToolButton:checked { background: %(press)s; }"
        "QToolButton::menu-indicator { image: none; width: 0px; }"
    ) % c


# Iconos lineales de 16x16 dibujados sobre la cuadricula de pixeles (lineas de 1 px en
# coordenadas .5) para que se vean nitidos. Se pintan con el color del texto de la barra.
# Los que abren un menu llevan un pequeño triangulo abajo a la derecha.
_TRI = '<path d="M11 12.5h5l-2.5 3z" fill="{c}"/>'
_ICONS = {
    # mapa doblado
    "map": '<g fill="none" stroke="{c}" stroke-width="1.3" stroke-linejoin="round">'
           '<path d="M1.5 3.5 5.5 2l5 1.5 4-1.5v10.5l-4 1.5-5-1.5-4 1.5z"/><path d="M5.5 2v10.5M10.5 3.5V14"/></g>',
    # hoja con su mapa y su leyenda
    "layout": '<g fill="none" stroke="{c}" stroke-width="1.3" stroke-linejoin="round">'
              '<rect x="1.5" y="2.5" width="13" height="11" rx="1.2"/><path d="M4 5.5h5v5H4zM11 6h1.5M11 8h1.5M11 10h1.5"/></g>',
    # dos lienzos lado a lado
    "side": '<g fill="none" stroke="{c}" stroke-width="1">'
            '<rect x="0.5" y="1.5" width="5" height="10"/><rect x="7.5" y="1.5" width="5" height="10"/></g>'
            '<rect x="1" y="2" width="4" height="2" fill="{c}"/><rect x="8" y="2" width="4" height="2" fill="{c}"/>'
            + _TRI,
    # eslabones de cadena
    "link": '<g fill="none" stroke="{c}" stroke-width="1.5" stroke-linecap="round">'
            '<path d="M4.8 8.2 8.2 4.8"/>'
            '<path d="M6 3.4 7.6 1.8a2.6 2.6 0 0 1 3.6 3.6L9.6 7"/>'
            '<path d="M7 9.6 5.4 11.2a2.6 2.6 0 0 1-3.6-3.6L3.4 6"/></g>' + _TRI,
    # escena 3D: bloques sobre el suelo
    "scene": '<g fill="none" stroke="{c}" stroke-width="1.2" stroke-linejoin="round">'
             '<path d="M1 14.5h14M2.5 14.5V6l3-1.5v10M8 14.5V1.5l3.5 2v11M11.5 7.5h2.5v7"/></g>',
    # catalogo: arbol de elementos
    "catalog": '<g fill="none" stroke="{c}" stroke-width="1">'
               '<rect x="1.5" y="1.5" width="5" height="3"/>'
               '<rect x="7.5" y="6.5" width="7" height="3"/>'
               '<rect x="7.5" y="11.5" width="7" height="3"/>'
               '<path d="M3.5 4.5v9h4M3.5 8.5h4"/></g>',
}


def _icon_svg(kind, color):
    body = _ICONS.get(kind, "").replace("{c}", color)
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">%s</svg>'
            % body).encode("utf-8")


try:
    from qgis.PyQt.QtGui import QIconEngine
    from qgis.PyQt.QtSvg import QSvgRenderer

    class _VectorIconEngine(QIconEngine):
        """Dibuja el SVG al tamaño exacto en pixeles de la pantalla (también con escalado de
        Windows 125 % / 150 %): sin reescalar una imagen, el icono no se ve borroso."""

        def __init__(self, data, active=None):
            super().__init__()
            self._data, self._active = data, active
            self._renderer = QSvgRenderer(data)
            self._on = QSvgRenderer(active) if active else self._renderer

        def paint(self, painter, rect, mode, state):
            if mode == qenum(QIcon, "Mode", "Disabled"):
                painter.setOpacity(0.4)
            on = state == qenum(QIcon, "State", "On") or mode == qenum(QIcon, "Mode", "Selected")
            (self._on if on else self._renderer).render(painter, QRectF(rect))

        def pixmap(self, size, mode, state):
            from qgis.PyQt.QtGui import QPainter, QPixmap
            pm = QPixmap(size)
            pm.fill(qenum(Qt, "GlobalColor", "transparent"))
            painter = QPainter(pm)
            painter.setRenderHint(qenum(QPainter, "RenderHint", "Antialiasing"), True)
            self.paint(painter, pm.rect(), mode, state)
            painter.end()
            return pm

        def clone(self):
            return _VectorIconEngine(self._data, self._active)
except Exception:       # sin QtSvg: se usa una imagen fija
    _VectorIconEngine = None


def strip_icon(kind, color, active=None):
    """Icono de la barra en el color indicado (y en `active` si está elegido), dibujado en vectorial."""
    data = _icon_svg(kind, color)
    if _VectorIconEngine is not None:
        return QIcon(_VectorIconEngine(data, _icon_svg(kind, active) if active else None))
    from qgis.PyQt.QtGui import QPixmap
    pm = QPixmap()
    pm.loadFromData(data, "SVG")
    return QIcon(pm)


class ProTabBar(QTabBar):
    """QTabBar con botones de cierre propios (visibles solo en activa/hover)."""

    closeClicked = pyqtSignal(int)
    detachRequested = pyqtSignal(int, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.colors = style_colors()
        self._hover = -1
        self._pressed_key = None
        self._press_global = None
        self._side = qenum(QTabBar, "ButtonPosition", "RightSide")
        h = self.row_height()
        self.setFixedHeight(h)
        self.setMouseTracking(True)
        self.setTabsClosable(False)
        self.setMovable(True)
        self.setExpanding(False)
        self.setDrawBase(False)
        self.setDocumentMode(True)
        self.setUsesScrollButtons(True)
        self.setElideMode(qenum(Qt, "TextElideMode", "ElideRight"))
        self.setStyleSheet(tabbar_stylesheet(self.colors, h))
        self.currentChanged.connect(lambda *_: self.refresh_close_buttons())

    def apply_colors(self, colors):
        self.colors = colors
        self.setStyleSheet(tabbar_stylesheet(colors, self.row_height()))
        for i in range(self.count()):
            b = self.tabButton(i, self._side)
            if b is not None:
                b.setProperty("mm_sel", None)    # fuerza a re-aplicar el estilo del boton
        self.refresh_close_buttons()

    def row_height(self):
        # Margen visual pequeno para separar la barra del borde del lienzo.
        return max(22, self.fontMetrics().height() + 7)

    # ------------------------------------------------------------- pestanas
    def add_map_tab(self, icon, text, map_id):
        return self.add_view_tab(icon, text, "map:" + str(map_id), tr("Cerrar vista (el mapa sigue en el Catálogo)"))

    def add_layout_tab(self, icon, text, layout_name):
        return self.add_view_tab(icon, text, "layout:" + str(layout_name), tr("Cerrar Layout"))

    def add_view_tab(self, icon, text, view_key, close_tip):
        i = self.addTab(icon, text)
        self.setTabData(i, view_key)
        btn = QToolButton(self)
        btn.setText("\u2715")
        btn.setToolTip(close_tip)
        btn.setAutoRaise(True)
        btn.setFocusPolicy(qenum(Qt, "FocusPolicy", "NoFocus"))
        btn.setCursor(QCursor(qenum(Qt, "CursorShape", "ArrowCursor")))
        btn.setProperty("mm_sel", None)
        btn.clicked.connect(lambda _c=False, b=btn: self._on_close_clicked(b))
        self.setTabButton(i, self._side, btn)
        return i

    def _on_close_clicked(self, btn):
        idx = self.tabAt(btn.mapTo(self, btn.rect().center()))
        if idx >= 0:
            self.closeClicked.emit(idx)

    def refresh_close_buttons(self):
        cur = self.currentIndex()
        for i in range(self.count()):
            b = self.tabButton(i, self._side)
            if b is None:
                continue
            sel = (i == cur)
            if b.property("mm_sel") != sel:      # el estilo cambia entre activa e inactiva
                b.setProperty("mm_sel", sel)
                b.setStyleSheet(close_button_stylesheet(self.colors, sel))
            b.setVisible(sel or i == self._hover)

    # --------------------------------------------------------------- hover
    def _set_hover(self, idx):
        if idx != self._hover:
            self._hover = idx
            self.refresh_close_buttons()

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
        self._set_hover(self.tabAt(pos))

    def mousePressEvent(self, event):
        pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
        idx = self.tabAt(pos)
        self._pressed_key = self.tabData(idx) if idx >= 0 else None
        self._press_global = (event.globalPosition().toPoint() if hasattr(event, "globalPosition")
                              else event.globalPos())
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
        global_pos = (event.globalPosition().toPoint() if hasattr(event, "globalPosition")
                      else event.globalPos())
        moved = (self._press_global is not None and
                 (global_pos - self._press_global).manhattanLength() >= QApplication.startDragDistance())
        detach_key = (self._pressed_key if moved and self._pressed_key is not None
                      and not self.rect().contains(pos) else None)
        super().mouseReleaseEvent(event)
        self._pressed_key = None
        self._press_global = None
        if detach_key is not None:
            for i in range(self.count()):
                if self.tabData(i) == detach_key:
                    self.detachRequested.emit(i, global_pos)
                    break

    def leaveEvent(self, event):
        super().leaveEvent(event)
        # El cursor puede haber pasado al boton de cerrar (hijo de la barra): no cuenta como salir.
        if not self.rect().contains(self.mapFromGlobal(QCursor.pos())):
            self._set_hover(-1)


def retire(widget, window):
    """Quita un widget para siempre. Se queda como hijo de la ventana hasta que Qt lo borre: al cerrar QGIS ya no hay quien
    atienda `deleteLater` y uno sin padre sobrevivía a la aplicación; en Windows eso cerraba QGIS con un error."""
    widget.hide()
    widget.setParent(window)
    widget.deleteLater()


class StripPlacer(QObject):
    """Coloca la barra encima del lienzo, dentro del widget central de QGIS.

    Se reserva arriba un margen del alto de la barra en el layout del widget central
    y la barra se superpone en ese hueco: queda pegada al lienzo, sin separadores de dock."""

    def __init__(self, strip, host, canvas=None, overlap=None):
        super().__init__(host)
        lay = host.layout() if host is not None else None
        if lay is None:
            raise ValueError(tr("el widget central no tiene layout"))
        self.strip, self.host, self.lay = strip, host, lay
        self._saved = lay.contentsMargins()
        m = self._saved
        # El lienzo de QGIS empieza unos px mas abajo que su contenedor (marco): ese hueco
        # se cubre con la barra para que quede realmente pegada al mapa. 'overlap' lo fija a mano.
        off = 2 if overlap is None else int(overlap)
        if canvas is not None and overlap is None:
            try:
                lay.activate()
                y = canvas.viewport().mapTo(host, QPoint(0, 0)).y() - m.top()
                if 1 <= y <= 4:
                    off = y
            except Exception:
                pass
        lay.setContentsMargins(m.left(), m.top() + max(strip.height() - off, 0), m.right(), m.bottom())
        strip.setParent(host)
        self.place()
        strip.show()
        host.installEventFilter(self)

    def place(self):
        self.strip.setGeometry(0, 0, self.host.width(), self.strip.height())
        self.strip.raise_()

    def eventFilter(self, obj, event):
        if obj is self.host and event.type() in (
            qenum(QEvent, "Type", "Resize"), qenum(QEvent, "Type", "Show")
        ):
            self.place()
        return False

    def detach(self):
        """Quita la barra del contenedor SIN destruirla (se reutiliza en otro diseñador)."""
        try:
            self.host.removeEventFilter(self)
            m = self._saved
            self.lay.setContentsMargins(m.left(), m.top(), m.right(), m.bottom())
        except RuntimeError:
            pass    # el diseñador ya se destruyo
        try:
            self.strip.hide()
            self.strip.setParent(None)
        except RuntimeError:
            pass

    def remove(self):
        try:
            self.host.removeEventFilter(self)
            m = self._saved
            self.lay.setContentsMargins(m.left(), m.top(), m.right(), m.bottom())
            retire(self.strip, self.host.window())
        except RuntimeError:
            pass    # QGIS ya esta cerrando la ventana
