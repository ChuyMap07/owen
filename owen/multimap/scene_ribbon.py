"""Cinta de opciones de la escena 3D: pestañas con grupos de botones, como en una escena de ArcGIS Pro. No sabe de escenas: sólo
acomoda lo que le da `scene_page.py`. Cuando no cabe, los grupos de la derecha se quedan sólo con sus iconos. Mide lo mismo que las
barras de QGIS que sustituye (`set_room`), para que las pestañas de los mapas no brinquen al pasar de un mapa a una escena."""
from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QLayout, QMenu, QSizePolicy, QStackedWidget, QTabBar, QToolBar, QToolButton,
                                 QVBoxLayout, QWidget)

from ..core.i18n import tr
from .common import qenum
from .scene_icons import icon

BIG, LOW, SMALL = 26, 18, 16          # LOW: el botón grande cuando la cinta es baja


def style(t):
    return """
#sceneRibbon { background: %(bg_side)s; }
#sceneRibbon QTabBar { background: transparent; border: none; }
#sceneRibbon QTabBar::tab { background: transparent; color: %(text_secondary)s; border: none; border-bottom: 2px solid transparent;
  padding: 4px 12px 3px 12px; margin: 0px; }
#sceneRibbon QTabBar::tab:hover { color: %(text_primary)s; }
#sceneRibbon QTabBar::tab:selected { color: %(text_primary)s; border-bottom: 2px solid %(accent)s; }
#sceneRibbonBody { background: %(bg_surface)s; border: 1px solid %(border_subtle)s; border-radius: 6px; }
#sceneRibbon QToolButton { background: transparent; color: %(text_chip)s; border: 1px solid transparent; border-radius: 4px; padding: 2px 5px; }
#sceneRibbon QToolButton:hover { background: %(bg_elevated)s; }
#sceneRibbon QToolButton:checked { background: %(accent_soft)s; border: 1px solid %(accent)s; }
#sceneRibbon QToolButton:disabled { color: %(text_muted)s; }
#sceneRibbon QToolButton::menu-indicator { image: none; width: 0px; }
#sceneRibbon QLabel { color: %(text_secondary)s; background: transparent; }
#sceneRibbon QFrame#sceneLine { background: %(border_subtle)s; border: none; }
""" % t


class RibbonBar(QToolBar):
    """La cinta de la escena que se ve, como barra de la ventana principal: ocupa el lugar de las de QGIS y así ni las pestañas ni
    los paneles de la derecha se mueven. La cinta es de su escena; aquí sólo está de paso."""

    class Host(QWidget):
        def sizeHint(self):                  # angosto: una barra esconde lo que no le cabe
            held = self.layout().itemAt(0)
            return QSize(60, held.widget().sizeHint().height() if held is not None else 0)

        minimumSizeHint = sizeHint

    def __init__(self, window):
        super().__init__("Owen", window)
        self.setObjectName("OwenSceneRibbon")
        self.setMovable(False)
        self.setFloatable(False)
        self.toggleViewAction().setVisible(False)
        self.setStyleSheet("QToolBar#OwenSceneRibbon { border: none; padding: 0px; margin: 0px; spacing: 0px; }")
        self.layout().setContentsMargins(0, 0, 0, 0)
        self.host = self.Host()
        self.host.setSizePolicy(qenum(QSizePolicy, "Policy", "Expanding"), qenum(QSizePolicy, "Policy", "Fixed"))
        lay = QVBoxLayout(self.host)
        lay.setContentsMargins(0, 0, 0, 0)
        self.addWidget(self.host)
        top = qenum(Qt, "ToolBarArea", "TopToolBarArea")
        window.addToolBarBreak(top)
        window.addToolBar(top, self)
        self.hide()

    def lend(self, ribbon):
        self.host.layout().addWidget(ribbon)
        ribbon.show()
        self.host.updateGeometry()
        self.show()


class Group(QWidget):
    """Un grupo de la cinta. `items`: botones grandes (icono y texto abajo), columnas de botones chicos o un widget propio."""

    def __init__(self, title, parent):
        super().__init__(parent)
        self.buttons, self.grids, self.compact = [], [], False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 3, 6, 2)
        lay.setSpacing(1)
        self.row = QHBoxLayout()
        self.row.setSpacing(2)
        lay.addLayout(self.row, 1)
        self.title = QLabel(title)
        self.title.setAlignment(qenum(Qt, "AlignmentFlag", "AlignCenter"))
        font = self.title.font()
        font.setPointSizeF(max(6.5, font.pointSizeF() * .85))
        self.title.setFont(font)
        self.title.setSizePolicy(qenum(QSizePolicy, "Policy", "Preferred"), qenum(QSizePolicy, "Policy", "Fixed"))
        lay.addWidget(self.title)

    def set_compact(self, on):
        if on == self.compact:
            return
        self.compact = on
        only = qenum(Qt, "ToolButtonStyle", "ToolButtonIconOnly")
        for b, normal in self.buttons:
            b.setToolButtonStyle(only if on else normal)
        self.layout().invalidate()
        self.layout().activate()             # sin esto las filas de adentro siguen dando el ancho de antes


    def set_low(self, on):
        """Baja: sin el nombre del grupo, iconos menores y los botones chicos de a dos por columna."""
        self.title.setVisible(not on)
        self.layout().setContentsMargins(*((5, 1, 5, 1) if on else (6, 3, 6, 2)))
        under = qenum(Qt, "ToolButtonStyle", "ToolButtonTextUnderIcon")
        for b, normal in self.buttons:
            if normal == under:
                b.setIconSize(QSize(LOW, LOW) if on else QSize(BIG, BIG))
        rows = 2 if on else 3
        for grid, buttons in self.grids:
            for b in buttons:
                grid.removeWidget(b)
            for i, b in enumerate(buttons):
                grid.addWidget(b, i % rows, i // rows)
        self.layout().invalidate()
        self.layout().activate()


class Ribbon(QWidget):
    def __init__(self, tokens, parent=None):
        super().__init__(parent)
        self.t, self.pages, self.named = tokens, [], {}
        self.room, self.low = None, False
        self.setObjectName("sceneRibbon")
        self.setAttribute(qenum(Qt, "WidgetAttribute", "WA_StyledBackground"), True)
        self.setStyleSheet(style(tokens))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 0, 4, 4)
        lay.setSpacing(2)
        lay.setSizeConstraint(qenum(QLayout, "SizeConstraint", "SetNoConstraint"))      # la cinta nunca ensancha la ventana
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.bar = QTabBar()
        self.bar.setDrawBase(False)
        self.bar.setExpanding(False)
        self.bar.setFocusPolicy(qenum(Qt, "FocusPolicy", "NoFocus"))
        top.addWidget(self.bar)
        top.addStretch(1)
        self.fold = QToolButton()
        self.fold.setIconSize(QSize(SMALL, SMALL))
        self.fold.setAutoRaise(True)
        self.fold.clicked.connect(lambda *_: self.set_folded(self.body.isVisibleTo(self)))
        top.addWidget(self.fold)
        lay.addLayout(top)
        self.body = QStackedWidget()
        self.body.setObjectName("sceneRibbonBody")
        self.body.setSizePolicy(qenum(QSizePolicy, "Policy", "Ignored"), qenum(QSizePolicy, "Policy", "Fixed"))
        lay.addWidget(self.body)
        self.bar.currentChanged.connect(self._turn)
        self.bar.tabBarDoubleClicked.connect(lambda *_: self.set_folded(self.body.isVisibleTo(self)))
        self.setSizePolicy(qenum(QSizePolicy, "Policy", "Ignored"), qenum(QSizePolicy, "Policy", "Fixed"))
        self.set_folded(False)

    # ------------------------------------------------------ construir
    def add_tab(self, title):
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(2, 0, 2, 0)
        row.setSpacing(0)
        row.setSizeConstraint(qenum(QLayout, "SizeConstraint", "SetNoConstraint"))
        row.addStretch(1)
        self.pages.append((page, []))
        self.body.addWidget(page)
        self.bar.addTab(title)
        return len(self.pages) - 1

    def add_group(self, tab, title):
        page, groups = self.pages[tab]
        group = Group(title, page)
        row = page.layout()
        if groups:
            line = QFrame()
            line.setObjectName("sceneLine")
            line.setFixedWidth(1)
            row.insertWidget(row.count() - 1, line)
        row.insertWidget(row.count() - 1, group)
        groups.append(group)
        return group

    def button(self, name, text, tip, slot=None, checkable=False, menu=None, big=True):
        b = QToolButton()
        b.setIcon(icon(name, self.t["text_chip"], self.t["accent_text"]))
        b.setIconSize(QSize(BIG, BIG) if big else QSize(SMALL, SMALL))
        b.setText(text + (" ▾" if menu is not None else ""))
        b.setToolTip("<b>%s</b><br>%s" % (text, tip) if tip else text)
        b.setAccessibleName(text)
        b.setAutoRaise(True)
        b.setCheckable(checkable)
        b.setFocusPolicy(qenum(Qt, "FocusPolicy", "NoFocus"))
        b.setToolButtonStyle(qenum(Qt, "ToolButtonStyle", "ToolButtonTextUnderIcon" if big else "ToolButtonTextBesideIcon"))
        b.setSizePolicy(qenum(QSizePolicy, "Policy", "Preferred"), qenum(QSizePolicy, "Policy", "Expanding" if big else "Fixed"))
        if menu is not None:
            m = QMenu(b)
            m.aboutToShow.connect(lambda: (m.clear(), menu(m)))
            b.setMenu(m)
            b.setPopupMode(qenum(QToolButton, "ToolButtonPopupMode", "InstantPopup"))
        elif slot is not None:
            b.clicked.connect(slot)
        return b

    def big(self, group, key, *args, **kwargs):
        b = self.button(*args, **kwargs)
        group.buttons.append((b, b.toolButtonStyle()))
        group.row.addWidget(b)
        self.named[key] = b
        return b

    def small(self, group, *rows):
        """Botones chicos de a tres por columna: (clave, icono, texto, ayuda, acción, …)."""
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(2)
        grid.setVerticalSpacing(0)
        buttons = []
        for i, (key, *args) in enumerate(rows):
            options = args.pop() if isinstance(args[-1], dict) else {}
            b = self.button(*args, big=False, **options)
            group.buttons.append((b, b.toolButtonStyle()))
            grid.addWidget(b, i % 3, i // 3)
            self.named[key] = b
            buttons.append(b)
        group.grids.append((grid, buttons))
        group.row.addLayout(grid)

    def finish(self):
        """Todas las pestañas con la misma altura: al cambiar no brinca la escena."""
        self.full = self._tallest() + 4
        self._size()

    def _tallest(self):
        return max(page.layout().sizeHint().height() for page, _g in self.pages)

    def set_room(self, height):
        """`height`: el alto que debe ocupar toda la cinta; None = el suyo."""
        if height != self.room:
            self.room = height
            self._size()

    def _size(self):
        around = self.layout().contentsMargins().bottom() + self.layout().spacing() + max(self.bar.sizeHint().height(), self.fold.sizeHint().height())
        room = self.full if self.room is None else self.room - around
        low = room < self.full
        if low != self.low:
            self.low = low
            self.setStyleSheet(style(self.t) + ("#sceneRibbon QToolButton { padding: 0px 5px; }" if low else ""))
            for _page, groups in self.pages:
                for g in groups:
                    g.set_low(low)
        tall = max(room, self._tallest() + 2) if low else room
        self.body.setFixedHeight(tall)
        if self.room is not None:
            self.room = max(self.room, tall + around)       # lo que de verdad mide: hay un mínimo para que se lean los botones
        self.resized()
        self.fit()

    def resized(self):
        self.updateGeometry()
        if self.parentWidget() is not None:
            self.parentWidget().updateGeometry()

    # ------------------------------------------------------ comportamiento
    def _turn(self, i):
        self.body.setCurrentIndex(i)
        if not self.body.isVisibleTo(self):
            self.set_folded(False)
        self.fit()

    def set_folded(self, on):
        self.body.setVisible(not on)
        self.fold.setIcon(icon("abrir" if on else "plegar", self.t["text_secondary"], self.t["text_secondary"]))
        self.fold.setToolTip(tr("Mostrar la cinta") if on else tr("Ocultar la cinta"))
        self.resized()

    def fit(self):
        """Compacta de derecha a izquierda hasta que quepa."""
        if not self.pages:
            return
        page, groups = self.pages[max(0, self.bar.currentIndex())]
        room = self.width() - 16
        if room <= 50:
            return
        for g in groups:
            g.set_compact(False)
        for g in reversed(groups):
            if sum(x.sizeHint().width() + 1 for x in groups) <= room:
                break
            g.set_compact(True)
        page.layout().activate()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()
