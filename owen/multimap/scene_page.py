# -*- coding: utf-8 -*-
"""Página de una escena 3D en la vista central, con el orden de una escena de ArcGIS Pro: arriba la cinta, a la izquierda el Contenido,
en medio la vista con la barra de pestañas (viaja aquí mientras la escena está a la vista) y abajo la barra de estado.

`book` (tools/scene_view.py) es quien sabe de escenas: aquí sólo se le avisa lo que se pulsó."""

from qgis.PyQt.QtCore import QPoint, QTimer, Qt
from qgis.PyQt.QtGui import QCursor
from qgis.PyQt.QtWidgets import (QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QProgressBar, QPushButton, QSplitter,
                                 QToolBar, QToolButton, QVBoxLayout, QWidget)

from ..core import symbol3d
from ..core.i18n import tr
from ..ui import theme
from .attribute_table import _StripHolder
from .common import qenum
from .scene_icons import icon
from .scene_ribbon import Ribbon

SIDES = (("sur", "Desde el sur"), ("oeste", "Desde el oeste"), ("norte", "Desde el norte"), ("este", "Desde el este"), ("arriba", "Desde arriba"))
RELIEF = (1, 1.5, 2, 3, 5)
HEIGHTS = (250, 500, 1000, 2500, 5000, 10000, 25000, 50000, 100000, 250000, 500000)
BACKGROUNDS = (("claro", "Claro"), ("cielo", "Azul cielo"), ("blanco", "Blanco"), ("oscuro", "Oscuro"))


def scene_icon():
    t = theme.tokens()
    return icon("escena", t["text_chip"], t["accent_text"], t["on_accent"])


def meters(value):
    return "{:,.0f} m".format(value).replace(",", " ")


class Setup(QWidget):
    """Una escena nueva pregunta su zona aquí mismo, sin ventanas aparte."""

    def __init__(self, page, t):
        super().__init__(page)
        self.page = page
        outer = QVBoxLayout(self)
        outer.addStretch(1)
        line = QHBoxLayout()
        line.addStretch(1)
        card = QFrame()
        card.setObjectName("sceneSetup")
        card.setMaximumWidth(460)
        card.setStyleSheet(theme.base_qss(t) + "QFrame#sceneSetup { background: %(bg_surface)s; border: 1px solid %(border_subtle)s; border-radius: 10px; }"
                           "QFrame#sceneSetup QLabel { background: transparent; color: %(text_chip)s; }" % t)
        line.addWidget(card, 4)
        line.addStretch(1)
        outer.addLayout(line)
        outer.addStretch(2)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(8)
        title = QLabel(tr("¿Qué zona quieres ver en 3D?"))
        title.setStyleSheet("font-size: 17px; font-weight: 600;")
        lay.addWidget(title)
        self.place = QLineEdit()
        self.place.setPlaceholderText(tr("Un cerro, un municipio, una capa o «lat, lon, 5 km»"))
        self.place.returnPressed.connect(self._typed)
        lay.addWidget(self.place)
        lay.addWidget(QLabel(tr("Terreno")))
        self.dem = QComboBox()
        lay.addWidget(self.dem)
        row = QHBoxLayout()
        self.b_view = QPushButton(tr("Usar lo que se ve en el mapa"))
        self.b_view.clicked.connect(lambda *_: self.start(""))
        self.b_go = QPushButton(tr("Crear escena"))
        theme.set_class(self.b_go, "primary")
        self.b_go.clicked.connect(self._typed)
        self.b_stop = QPushButton(tr("Detener"))
        self.b_stop.clicked.connect(lambda *_: self.page.book.halt())
        self.b_back = QPushButton(tr("Regresar"))
        self.b_back.clicked.connect(lambda *_: self.page.zone_done())
        self.b_back.hide()
        for b in (self.b_back, self.b_view, self.b_stop, self.b_go):
            row.addWidget(b)
        lay.addLayout(row)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        lay.addWidget(self.bar)
        self.said = QLabel("")
        self.said.setWordWrap(True)
        lay.addWidget(self.said)
        self.busy(False)

    def showEvent(self, event):
        super().showEvent(event)
        if self.b_go.isEnabled():
            keep = self.dem.currentData()
            self.dem.clear()
            self.dem.addItem(tr("Automático (tu MDE o Copernicus de 30 m)"), "")
            for layer in self.page.book.grounds():
                self.dem.addItem(layer.name(), layer.id())
            self.dem.setCurrentIndex(max(0, self.dem.findData(keep)))

    def _typed(self):
        self.start(self.place.text().strip()) if self.place.text().strip() else self.say(tr("Escribe un lugar o usa lo que se ve en el mapa."))

    def start(self, area):
        self.page.book.make(self.page.scene_id, area, self.dem.currentData() or "")

    def busy(self, on, percent=-1, text=""):
        for w in (self.place, self.dem, self.b_view, self.b_go, self.b_back):
            w.setEnabled(not on)
        self.b_stop.setVisible(on)
        self.bar.setVisible(on)
        self.bar.setRange(0, 100 if percent > 0 else 0)
        self.bar.setValue(int(max(0, percent)))
        self.said.setText(text)

    def say(self, text):
        self.said.setText(text)


class ScenePage(QWidget):
    def __init__(self, scene_id, strip_height, book, parent=None):
        super().__init__(parent)
        self.scene_id, self.book, self.content = scene_id, book, None
        self.t = t = theme.tokens()
        self.panel = self.navigator = None   # la simbología se crea al pedirla; el navegador, con la vista
        self.nav_on, self.setup, self.chosen, self._last, self._cursor = True, None, "", {}, None
        self.setObjectName("scenePage")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.ribbon = Ribbon(t, self)
        lay.addWidget(self.ribbon)
        from .scene_contents import Contents
        self.contents = Contents(self, t)
        center = QWidget()
        column = QVBoxLayout(center)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.header = _StripHolder(self)
        self.header.setFixedHeight(strip_height)
        column.addWidget(self.header)
        self.wait = QLabel(tr("Preparo la escena 3D…"))
        self.wait.setAlignment(qenum(Qt, "AlignmentFlag", "AlignCenter"))
        self.wait.setWordWrap(True)
        self.view = QVBoxLayout()
        self.view.setContentsMargins(0, 0, 0, 0)
        self.view.addWidget(self.wait)
        column.addLayout(self.view, 1)
        column.addWidget(self._status())
        self.body = QSplitter()
        self.body.setChildrenCollapsible(False)
        self.body.addWidget(self.contents)
        self.body.addWidget(center)
        self.body.setStretchFactor(0, 0)
        self.body.setStretchFactor(1, 1)
        self.body.setSizes([240, 900])
        lay.addWidget(self.body, 1)
        self._fill_ribbon()
        self.clock = QTimer(self)            # el ratón y la cámara se consultan: escuchar a la vista nativa desde Python es frágil
        self.clock.setInterval(120)
        self.clock.timeout.connect(self._tick)
        self.clock.start()

    # ====================================================== cinta
    def _fill_ribbon(self):
        r, b, native = self.ribbon, self.book, self._native
        tab = r.add_tab(tr("Mapa"))
        g = r.add_group(tab, tr("Navegar"))
        r.big(g, "explorar", "explorar", tr("Explorar"), tr("Arrastra para moverte, gira con el botón central y acerca con la rueda."),
              lambda *_: native("m3DActionCameraControl"), checkable=True)
        r.big(g, "todo", "todo", tr("Ver todo"), tr("La escena completa"), lambda *_: self.act("todo"))
        r.small(g, ("acercar", "acercar", tr("Acercar"), "", lambda *_: self.act("acercar")), ("alejar", "alejar", tr("Alejar"), "", lambda *_: self.act("alejar")),
                ("marcadores", "marcador", tr("Marcadores"), tr("Guarda la posición de la cámara para volver a ella"), None, {"menu": self._bookmarks}))
        g = r.add_group(tab, tr("Capas"))
        r.big(g, "datos", "datos", tr("Agregar datos"), tr("Abre el administrador de fuentes de datos de QGIS"), lambda *_: self.add_data())
        r.big(g, "base", "base", tr("Mapa base"), tr("Tiende un mapa o una imagen sobre el terreno"), menu=self._basemaps)
        g = r.add_group(tab, tr("Consultar"))
        r.big(g, "identificar", "identificar", tr("Identificar"), tr("Pulsa un objeto para ver sus datos"), lambda *_: native("m3DActionIdentify"), checkable=True)
        r.big(g, "medir", "medir", tr("Medir"), tr("Distancias sobre la escena"), lambda *_: native("m3DActionMeasurementLine"), checkable=True)
        r.big(g, "corte", "corte", tr("Corte"), tr("Corta la escena con una línea dibujada en el mapa"), menu=self._section)
        g = r.add_group(tab, tr("Escena"))
        r.big(g, "zona", "zona", tr("Zona"), tr("Cambia el lugar o el terreno de esta escena"), lambda *_: self.new_zone())
        r.big(g, "nueva", "escena", tr("Nueva escena"), tr("Abre otra escena en su pestaña"), lambda *_: b.create())
        r.big(g, "guardar", "guardar", tr("Guardar"), tr("Guarda el proyecto con sus mapas, layouts y escenas"), lambda *_: b.iface.actionSaveProject().trigger())

        tab = r.add_tab(tr("Vista"))
        g = r.add_group(tab, tr("Mirar desde"))
        r.small(g, *[(side, side, tr(text), "", lambda *_, s=side: b.change(self.scene_id, side=s)) for side, text in SIDES])
        g = r.add_group(tab, tr("Efectos"))
        r.big(g, "sombras", "sombras", tr("Sombras"), tr("El sol proyecta la sombra del relieve y los edificios"), lambda *_: native("m3DActionEnableShadows"), checkable=True)
        r.big(g, "oclusion", "oclusion", tr("Profundidad"), tr("Oscurece las esquinas y los valles"), lambda *_: native("m3DActionEnableAmbientOcclusion"), checkable=True)
        r.big(g, "contornos", "contornos", tr("Contornos"), tr("Remarca los bordes del relieve"), lambda *_: native("m3DActionEnableEyeDome"), checkable=True)
        r.big(g, "fondo", "fondo", tr("Fondo"), "", menu=self._backgrounds)
        g = r.add_group(tab, tr("Enlazar con el mapa"))
        r.small(g, ("sigue_mapa", "enlazar", tr("El mapa sigue a la escena"), "", lambda *_: native("m3DActionSync2DNavTo3D"), {"checkable": True}),
                ("sigue_escena", "enlazar", tr("La escena sigue al mapa"), "", lambda *_: native("m3DActionSync3DNavTo2D"), {"checkable": True}),
                ("area", "mapa", tr("Ver mi cámara en el mapa"), "", lambda *_: native("m3DActionShowFrustumPolygon"), {"checkable": True}))
        g = r.add_group(tab, tr("Ventanas"))
        r.big(g, "contenido", "contenido", tr("Contenido"), "", lambda on: self.contents.setVisible(on), checkable=True)
        r.big(g, "simbologia", "simbologia", tr("Simbología"), tr("Altura, forma y color de cada capa"), self.show_panel, checkable=True)
        self.b_layers = r.named["simbologia"]
        r.small(g, ("navegador", "navegador", tr("Navegador"), "", self._navigator, {"checkable": True}),
                ("ventana", "ventana", tr("En su ventana"), "", lambda *_: b.manager().scene_to_window(self.scene_id, 0)))
        r.named["contenido"].setChecked(True)
        r.named["navegador"].setChecked(True)

        tab = r.add_tab(tr("Superficie"))
        g = r.add_group(tab, tr("Exageración vertical"))
        self.b_relief = r.big(g, "exageracion", "exageracion", "×1", tr("Cuántas veces se estira el relieve"), menu=self._reliefs)
        self.spin = QDoubleSpinBox()
        self.spin.setRange(.1, 50)
        self.spin.setDecimals(1)
        self.spin.setSingleStep(.5)
        self.spin.setKeyboardTracking(False)
        self.spin.setPrefix("×")
        self.spin.setStyleSheet(theme.base_qss(self.t))
        self.spin.valueChanged.connect(lambda v: b.change(self.scene_id, exaggeration=round(v, 2)))
        g.row.addWidget(self.spin)
        g = r.add_group(tab, tr("Suelo"))
        self.c_walls = r.big(g, "paredes", "paredes", tr("Paredes"), tr("Cierra los bordes del terreno para que se vea como un bloque macizo"),
                             lambda on: b.change(self.scene_id, walls=bool(on)), checkable=True)
        r.big(g, "terreno", "suelo", tr("Cambiar terreno"), tr("Usa otro modelo de elevación u otra zona"), lambda *_: self.new_zone())
        g = r.add_group(tab, tr("Relieve con volumen"))
        r.big(g, "terrazas", "terrazas", tr("Terrazas"), tr("Convierte el relieve en una maqueta de capas apiladas"), lambda *_: b.ask_relief(self.scene_id, "terrazas"))
        r.big(g, "curvas", "curvas", tr("Curvas con volumen"), tr("Curvas de nivel gruesas a su altura"), lambda *_: b.ask_relief(self.scene_id, "curvas"))

        tab = self.layer_tab = r.add_tab(tr("Capa 3D"))
        g = r.add_group(tab, tr("Capa"))
        self.pick = QComboBox()
        self.pick.setMinimumWidth(120)
        self.pick.setMaximumWidth(210)
        self.pick.setStyleSheet(theme.base_qss(self.t))
        self.pick.activated.connect(lambda *_: self._choose(self.pick.currentData()))
        g.row.addWidget(self.pick)
        g = r.add_group(tab, tr("Elevación"))
        r.big(g, "elevation", "elevacion", tr("Elevación"), tr("Dónde se apoyan las entidades"), menu=lambda m: self._options(m, "elevation"))
        g = r.add_group(tab, tr("Extrusión"))
        r.big(g, "extrusion", "extrusion", tr("Tipo"), tr("Cómo se levanta la capa"), menu=lambda m: self._options(m, "extrusion"))
        r.big(g, "height", "campo", tr("Campo"), tr("El campo que da la altura"), menu=self._heights)
        r.big(g, "unit", "unidad", tr("Unidad"), "", menu=lambda m: self._options(m, "unit"))
        g = r.add_group(tab, tr("Dibujo"))
        r.big(g, "colors", "color", tr("Color"), "", menu=self._colors)
        r.big(g, "material", "modelo", tr("Material"), "", menu=lambda m: self._options(m, "material"))
        r.big(g, "mas", "simbologia", tr("Simbología"), tr("Todas las opciones de la capa"), lambda *_: self.symbology(self.chosen))

        tab = r.add_tab(tr("Compartir"))
        g = r.add_group(tab, tr("Guardar modelo"))
        for kind, drawing, text, tip in (("pagina", "pagina", "Página web", "Se gira con el dedo y abre sin Internet"),
                                         ("glb", "modelo", "Blender (GLB)", "También abre en el Visor 3D de Windows"),
                                         ("stl", "impresora", "Impresora 3D (STL)", "Un sólido cerrado, listo para imprimir")):
            r.big(g, kind, drawing, tr(text), tr(tip), lambda *_, k=kind: b.export(self.scene_id, k))
        g = r.add_group(tab, tr("Presentar"))
        r.big(g, "imagen", "imagen", tr("Imagen"), tr("Guarda lo que se ve"), lambda *_: native("m3DActionSaveAsImage"))
        r.big(g, "animacion", "animacion", tr("Animación"), tr("Recorrido de la cámara por fotogramas"), lambda *_: native("m3DActionAnimations"), checkable=True)
        r.finish()

    def _native(self, name):
        """Una acción de la vista 3D de QGIS: su barra se esconde y la cinta la usa por su nombre."""
        action = self.book.action(self.scene_id, name)
        if action is not None:
            action.trigger()
        QTimer.singleShot(0, self._sync)

    def _sync(self):
        """Los botones que se quedan marcados dicen lo mismo que la vista."""
        for key, name in (("explorar", "m3DActionCameraControl"), ("identificar", "m3DActionIdentify"), ("medir", "m3DActionMeasurementLine"),
                          ("sombras", "m3DActionEnableShadows"), ("oclusion", "m3DActionEnableAmbientOcclusion"), ("contornos", "m3DActionEnableEyeDome"),
                          ("sigue_mapa", "m3DActionSync2DNavTo3D"), ("sigue_escena", "m3DActionSync3DNavTo2D"), ("area", "m3DActionShowFrustumPolygon"),
                          ("animacion", "m3DActionAnimations")):
            action = self.book.action(self.scene_id, name)
            self.ribbon.named[key].setEnabled(action is not None)
            self.ribbon.named[key].setChecked(action is not None and action.isChecked())

    # ------------------------------------------------------ menús de la cinta
    def _bookmarks(self, menu):
        menu.addAction(tr("Guardar esta vista…")).triggered.connect(lambda *_: self._new_bookmark())
        found = self.book.bookmarks(self.scene_id)
        if found:
            menu.addSeparator()
            for i, (name, _camera) in enumerate(found):
                menu.addAction(name).triggered.connect(lambda *_, i=i: self.book.go_bookmark(self.scene_id, i))
            gone = menu.addMenu(tr("Quitar"))
            for i, (name, _camera) in enumerate(found):
                gone.addAction(name).triggered.connect(lambda *_, i=i: self.book.drop_bookmark(self.scene_id, i))

    def _new_bookmark(self):
        name, ok = QInputDialog.getText(self, tr("Marcador"), tr("Nombre de esta vista:"), text=tr("Vista %d") % (len(self.book.bookmarks(self.scene_id)) + 1))
        if ok and name.strip():
            self.book.add_bookmark(self.scene_id, name.strip())

    def _basemaps(self, menu):
        for key, text in self.book.BASEMAPS:
            menu.addAction(tr(text)).triggered.connect(lambda *_, k=key: self.book.basemap(k))
        menu.addSeparator()
        menu.addAction(tr("Sólo el relieve")).triggered.connect(lambda *_: self.book.basemap(""))

    def _section(self, menu):
        for name, text in (("m3DActionSetClippingPlanes", "Dibujar el corte en el mapa"), ("m3DActionDisableCrossSection", "Quitar el corte")):
            menu.addAction(tr(text)).triggered.connect(lambda *_, n=name: self._cut(n))

    def _cut(self, name):
        self._native(name)
        if name == "m3DActionSetClippingPlanes":
            self.book.to_map(self.scene_id)

    def _backgrounds(self, menu):
        now = self.book.scenes[self.scene_id].data["background"] or "claro"
        for key, text in BACKGROUNDS:
            a = menu.addAction(tr(text))
            a.setCheckable(True)
            a.setChecked(key == now)
            a.triggered.connect(lambda *_, k=key: self.book.background(self.scene_id, k))

    def _reliefs(self, menu):
        for k in RELIEF:
            menu.addAction("×%g" % k).triggered.connect(lambda _c=False, k=k: self.book.change(self.scene_id, exaggeration=k))

    def _navigator(self, on):
        self.nav_on = bool(on)
        if self.navigator is not None:
            self.navigator.set_wanted(self.nav_on)

    # ------------------------------------------------------ pestaña «Capa 3D»
    def layer(self, layer_id):
        return next((x for x, _on in (self.state() or {"layers": ()})["layers"] if x.id() == layer_id), None)

    def _config(self):
        layer = self.layer(self.chosen)
        if layer is None:
            return None, None
        try:
            return layer, symbol3d.read(layer)
        except symbol3d.Symbol3DError as exc:
            self.warn(tr(str(exc)))
            return None, None

    def _put(self, **changes):
        layer, config = self._config()
        if layer is None:
            return
        config.update(changes, enabled=True)
        try:
            symbol3d.apply(layer, config, self.book.scale(self.scene_id))
        except symbol3d.Symbol3DError as exc:
            self.warn(tr(str(exc)))
            return
        self.layers_changed()

    def _options(self, menu, key):
        layer, config = self._config()
        if layer is None:
            return
        for value, text in symbol3d.OPTIONS[key].items():
            a = menu.addAction(tr(text[0] if isinstance(text, tuple) else text))
            a.setCheckable(True)
            a.setChecked(config[key] == value)
            a.triggered.connect(lambda *_, v=value: self._put(**{key: v}))

    def _heights(self, menu):
        layer, config = self._config()
        if layer is None:
            return
        shape = {} if config["extrusion"] != "ninguna" else {"extrusion": "plana" if symbol3d._kind(layer) == 2 else "base"}
        for field in layer.fields():
            if field.isNumeric():
                a = menu.addAction(field.name())
                a.setCheckable(True)
                a.setChecked(config["height"] == field.name())
                a.triggered.connect(lambda *_, n=field.name(): self._put(height=n, **shape))
        menu.addSeparator()

        def fixed():
            value, ok = QInputDialog.getDouble(self, tr("Extrusión"), tr("Altura para todas las entidades:"), float(config["height_value"]), 0, 1000000, 1)
            if ok:
                self._put(height="", height_value=value, **shape)
        menu.addAction(tr("La misma altura para todas…")).triggered.connect(lambda *_: fixed())

    def _colors(self, menu):
        layer, config = self._config()
        if layer is None:
            return
        a = menu.addAction(tr("Colores del mapa"))
        a.setCheckable(True)
        a.setChecked(config["colors"] == "mapa")
        a.triggered.connect(lambda *_: self._put(colors="mapa"))

        def one():
            from qgis.PyQt.QtGui import QColor
            from qgis.PyQt.QtWidgets import QColorDialog
            color = QColorDialog.getColor(QColor(config["color"]), self)
            if color.isValid():
                self._put(colors="uno", color=color.name())
        menu.addAction(tr("Un solo color…")).triggered.connect(lambda *_: one())

    def _choose(self, layer_id):
        """La capa elegida manda en la cinta y en el panel de simbología."""
        self.chosen = layer_id or ""
        i = self.pick.findData(self.chosen)
        self.pick.setCurrentIndex(i)
        for key in ("elevation", "extrusion", "height", "unit", "colors", "material", "mas"):
            self.ribbon.named[key].setEnabled(i >= 0)
        if self.panel is not None and self.panel.isVisible() and i >= 0:
            self.panel.choose(self.chosen)

    def picked(self, layer_id):
        """Se eligió una capa en el Contenido."""
        self.pick.blockSignals(True)
        self.pick.clear()
        for layer, _on in (self.state() or {"layers": ()})["layers"]:
            if hasattr(layer, "renderer3D"):
                self.pick.addItem(layer.name(), layer.id())
        self.pick.blockSignals(False)
        self._choose(next((k for k in (layer_id, self.chosen, self.pick.itemData(0)) if k and self.pick.findData(k) >= 0), ""))

    def lift(self, layer_id, up):
        """Pasa una capa a «Capas 3D» o la deja tendida."""
        layer = self.layer(layer_id)
        if layer is None:
            return
        self.chosen = layer_id
        try:
            symbol3d.apply(layer, dict(symbol3d.read(layer), enabled=up), self.book.scale(self.scene_id))
        except symbol3d.Symbol3DError as exc:
            self.warn(tr(str(exc)))
        self.layers_changed()
        if up:
            self.ribbon.bar.setCurrentIndex(self.layer_tab)

    # ------------------------------------------------------ acciones
    def state(self):
        return self.book.state(self.scene_id)

    def act(self, name):
        if name in ("acercar", "alejar"):
            self.book.zoom(self.scene_id, .7 if name == "acercar" else 1 / .7)
        elif name == "al_norte":
            self.book.turn(self.scene_id, None)
        else:
            self.book.change(self.scene_id, side="arriba" if name == "arriba" else self.book.scenes[self.scene_id].data["side"])

    def add_data(self):
        self.book.iface.openDataSourceManagerPage("ogr")

    def show_layer(self, layer_id, on):
        self.book.show_layer(self.scene_id, layer_id, on)

    def zoom_layer(self, layer_id):
        self.book.zoom_layer(self.scene_id, layer_id)

    def symbology(self, layer_id):
        self.chosen = layer_id or self.chosen
        self.show_panel(True)
        self._choose(self.chosen)

    def new_zone(self):
        """Vuelve a preguntar la zona; la vista de antes sigue ahí hasta que haya otra."""
        self.ask_zone(cancel=self.content is not None)

    def warn(self, text):
        self.book.iface.messageBar().pushMessage(tr("Escena 3D"), text)

    # ====================================================== barra de estado
    def _status(self):
        t = self.t
        bar = QFrame()
        bar.setObjectName("sceneStatus")
        bar.setStyleSheet("#sceneStatus { background: %(bg_side)s; } #sceneStatus QLabel { color: %(text_secondary)s; }"
                          "#sceneStatus QToolButton { border: none; border-radius: 3px; padding: 2px; }"
                          "#sceneStatus QToolButton:hover { background: %(bg_elevated)s; }" % t)
        row = QHBoxLayout(bar)
        row.setContentsMargins(6, 2, 6, 2)
        row.setSpacing(8)
        self.height_box = QComboBox()
        self.height_box.setEditable(True)
        self.height_box.setInsertPolicy(qenum(QComboBox, "InsertPolicy", "NoInsert"))
        self.height_box.setToolTip(tr("Distancia de la cámara. Elige o escribe otra."))
        self.height_box.setFixedWidth(120)
        self.height_box.setStyleSheet(theme.base_qss(t))
        for h in HEIGHTS:
            self.height_box.addItem(meters(h))
        self.height_box.activated.connect(lambda *_: self._typed_height())
        self.height_box.lineEdit().returnPressed.connect(self._typed_height)
        row.addWidget(self.height_box)
        self.where = QLabel("")
        self.where.setAlignment(qenum(Qt, "AlignmentFlag", "AlignCenter"))
        row.addWidget(self.where, 1)
        self.selected = QLabel("")
        row.addWidget(self.selected)
        self.label = QLabel("")
        row.addWidget(self.label)
        b = QToolButton()
        b.setIcon(icon("contenido", t["text_chip"], t["accent_text"]))
        b.setToolTip(tr("Mostrar u ocultar el Contenido"))
        b.clicked.connect(lambda *_: self.ribbon.named["contenido"].click())
        row.addWidget(b)
        return bar

    def _typed_height(self):
        digits = "".join(c for c in self.height_box.currentText() if c.isdigit())
        if digits:
            self.book.zoom(self.scene_id, distance=float(digits))
        self.height_box.lineEdit().clearFocus()

    def _tick(self):
        if not self.isVisible() or self.content is None:
            return
        now = self.book.camera(self.scene_id)
        if now is None:
            return
        text = meters(now[3])
        if text != self._last.get("height") and not self.height_box.lineEdit().hasFocus():
            self._last["height"] = text
            self.height_box.setEditText(text)
        if self.navigator is not None:
            self.navigator.set_yaw(now[5])
            self.navigator.place()           # un panel que se abre mueve la vista sin avisarle
        chosen = self.book.selected(self.scene_id)
        self.selected.setText(tr("Seleccionadas: %d") % chosen)
        pos = QCursor.pos()
        if pos != self._cursor:
            self._cursor = pos
            found = self.book.under(self.scene_id, pos)
            if found is not None:
                lon, lat, z = found
                self.where.setText("%.6f°%s  %.6f°%s   %s" % (abs(lat), "N" if lat >= 0 else "S", abs(lon), tr("O") if lon < 0 else tr("E"), meters(z)))

    # ====================================================== vista
    def show_state(self, exaggeration, walls, text):
        self.b_relief.setText("×%g ▾" % exaggeration)
        self.spin.blockSignals(True)
        self.spin.setValue(exaggeration)
        self.spin.blockSignals(False)
        self.c_walls.setChecked(walls)
        self.label.setText(text)
        self.contents.later()

    def ask_zone(self, cancel=False, text=""):
        if self.setup is None:
            self.setup = Setup(self, self.t)
            self.view.addWidget(self.setup)
            self.setup.b_back.setVisible(cancel)
        self.wait.hide()
        if self.content is not None:
            self.content.hide()
        self.setup.show()
        self.setup.say(text)
        self.setup.place.setFocus()
        self.contents.later()

    def zone_done(self):
        """La zona quedó: el formulario se va."""
        if self.setup is not None:
            self.setup.hide()
            self.setup.deleteLater()
            self.setup = None
        if self.content is not None:
            self.content.show()

    def put(self, widget):
        """La vista 3D de QGIS entra en la página. Sus barras se esconden: la cinta las sustituye."""
        self.zone_done()
        self.content = widget
        self.wait.hide()
        self.view.insertWidget(0, widget, 1)
        widget.show()
        for part in widget.findChildren(QToolBar) + widget.findChildren(QWidget, "Q3DNavigationWidget"):
            part.hide()                      # por su tipo: en QGIS 4.0 sus barras no tienen nombre
        side = self.book.action(self.scene_id, "m3DActionToggleOnScreenNavigation")
        if side is not None and side.isChecked():
            side.trigger()                   # su brújula ocupa una columna completa; aquí va el navegador
        glass = next((w for w in widget.findChildren(QWidget) if w.metaObject().className() == "QWindowContainer"), None)
        if glass is not None:
            from .scene_navigator import Navigator
            self.navigator = Navigator(glass, self.t, self.act, lambda a: self.book.turn(self.scene_id, a), lambda a: self.book.tilt(self.scene_id, a))
            self.navigator.set_wanted(self.nav_on)
            self.glass = glass
        ask = self.book.action(self.scene_id, "m3DActionIdentify")
        if ask is not None:
            ask.toggled.connect(lambda on: self.book.identifying(self.scene_id, on))
        self._sync()

    def show_panel(self, on):
        if on and self.panel is None:
            from ..ui.panel_3d import Layer3DPanel
            self.panel = Layer3DPanel(lambda: self.book.layers(self.scene_id), lambda: self.book.scale(self.scene_id), self)
            self.panel.applied = self.contents.later
            self.panel.picked = self._panel_picked
            self.body.addWidget(self.panel)
            self.body.setStretchFactor(self.body.count() - 1, 0)
        if self.panel is not None:
            self.panel.setVisible(bool(on))
            if on:
                self.panel.refresh()
                if self.chosen:
                    self.panel.choose(self.chosen)
        self.b_layers.setChecked(bool(on))

    def _panel_picked(self, layer_id):
        """Se eligió otra capa en el panel: también manda en la cinta (si no, al primer cambio el panel regresaba a la de antes)."""
        if self.pick.findData(layer_id) >= 0:
            self._choose(layer_id)
        else:
            self.chosen = layer_id

    def layers_changed(self):
        self.contents.later()
        if self.panel is not None and self.panel.isVisible():
            self.panel.refresh()

    def lost(self, text):
        """QGIS cerró la vista 3D: la página queda lista para volver a abrirla."""
        self.content = self.navigator = None
        self.wait.setText(text)
        self.wait.show()

    def ribbon_home(self):
        """La cinta regresa a su página: mientras la escena está a la vista, la tiene la ventana principal."""
        if self.ribbon.parentWidget() is not self:
            self.layout().insertWidget(0, self.ribbon)
            self.ribbon.show()

    def nudge(self, dx, dy):
        """Mueve las pestañas: la cinta crece o encoge `dy` y el Contenido, `dx`."""
        if dy and self.ribbon.body.isVisibleTo(self.ribbon):
            self.ribbon.set_room((self.ribbon.room or self.ribbon.height()) + dy)
        sizes = self.body.sizes()
        if dx and self.contents.isVisibleTo(self) and self.contents.minimumWidth() <= sizes[0] + dx <= self.width() // 2:
            self.body.setSizes([sizes[0] + dx, sizes[1] - dx, *sizes[2:]])

    def fit_strip(self):
        self.layout().activate()
        for child in self.header.children():
            if isinstance(child, QWidget):
                child.setGeometry(0, 0, self.header.width(), self.header.height())

    def glass_point(self, pos):
        """El punto de la pantalla en la vista 3D, o None si el ratón está fuera."""
        glass = getattr(self, "glass", None)
        if self.content is None or glass is None:
            return None
        local = glass.mapFromGlobal(QPoint(pos))
        return local if glass.rect().contains(local) else None

    def closeEvent(self, event):
        """Cerrar su ventana aparte la regresa a su pestaña."""
        if self.isWindow():
            event.ignore()
            QTimer.singleShot(0, lambda: self.book.show(self.scene_id))
        else:
            super().closeEvent(event)
