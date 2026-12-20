"""Páginas de «Fuentes de datos» para lo nuevo de México: Marco Geoestadístico, Censo, Continuo de Elevaciones (CEM),
uso del suelo y vegetación (INEGI) y capas de biodiversidad de CONABIO.

Cada página es una tarjeta con lo que se pide (estado, carta o la capa activa), un botón «Descargar», «Ver lo
descargado» y «Abrir la carpeta». Llama a las mismas herramientas que el chat, así que el resultado es idéntico.
"""

import html
import os

from qgis.PyQt.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                                 QProgressBar, QPushButton, QTextBrowser, QVBoxLayout, QWidget)

from ..core.i18n import tr
from . import theme as _theme

# clave, nombre, etiqueta del menú, logo, subtítulo, carpeta dentro de las descargas
PAGES = [
    {"key": "marco", "tab": "Marco", "name": "Marco Geoestadístico", "tag": "Estados, municipios, localidades, AGEB",
     "logo": "inegi", "subtitle": "INEGI · la edición más reciente, por estado",
     "folder": "INEGI_Marco_Geoestadistico", "list": "list_marco_downloads"},
    {"key": "censo", "tab": "Censo", "name": "Censo de Población", "tag": "Población y vivienda en el mapa",
     "logo": "inegi", "subtitle": "INEGI · Censo 2020 unido al Marco Geoestadístico",
     "folder": "INEGI_Censo", "list": "list_census_downloads"},
    {"key": "cem", "tab": "Relieve (CEM)", "name": "Relieve (CEM)", "tag": "Continuo de Elevaciones, 15 m",
     "logo": "inegi", "subtitle": "INEGI · Continuo de Elevaciones Mexicano 4.0",
     "folder": "INEGI_CEM", "list": "list_cem_downloads"},
    {"key": "usv", "tab": "Uso de suelo", "name": "Uso de suelo y vegetación", "tag": "Escala 1:250 000, serie más reciente",
     "logo": "inegi", "subtitle": "INEGI · Uso del suelo y vegetación 1:250 000",
     "folder": "INEGI_Uso_Suelo", "list": "list_land_use_downloads"},
    {"key": "conabio", "tab": "CONABIO", "name": "CONABIO", "tag": "Áreas protegidas y regiones prioritarias",
     "logo": "conabio", "subtitle": "Geoportal del Sistema Nacional de Información sobre Biodiversidad",
     "folder": "CONABIO", "list": "list_conabio_downloads"},
    {"key": "ssn", "tab": "SSN", "name": "Servicio Sismológico Nacional", "tag": "Sismos de México",
     "logo": "ssn", "subtitle": "SSN · Instituto de Geofísica, UNAM",
     "folder": "SSN_Sismos", "list": "list_ssn_downloads"},
]

ABOUT = {
    "marco": "Límites oficiales de la edición más reciente (hoy la Encuesta Intercensal 2025). Se baja sólo el "
             "estado pedido; las capas llegan con bordes y sin relleno.",
    "censo": "Resultados por área del Censo de Población y Vivienda 2020 unidos por su clave al Marco. La capa "
             "llega coloreada por el porcentaje de la variable (o por densidad de población).",
    "cem": "Modelo digital de elevación de 15 m. La primera vez se baja el CEM nacional (9 GB, una sola vez y se "
           "reanuda si se corta); después cada recorte tarda segundos y no usa Internet.",
    "usv": "La serie más reciente de INEGI (hoy la Serie VIII). La primera vez se baja la capa nacional (600 MB, "
           "una sola vez); después cada recorte tarda segundos. Llega coloreada por clase.",
    "ssn": "Sismos con fecha, magnitud, profundidad y estado, como puntos (tamaño = magnitud, color = profundidad). "
           "Los recientes y los fuertes (desde 1900) vienen del SSN. Para un periodo con sismos chicos o años viejos "
           "Owen abre el catálogo oficial del SSN ya llenado: tú sólo resuelves el captcha y él sigue solo. Si no, "
           "lo pide a EMSC, donde el SSN publica sus localizaciones (M≥3).",
    "conabio": "Sólo lo que cae en la zona, como GeoPackage en EPSG:6372, coloreado. Las ANP federales son la "
               "versión más reciente de la CONANP.",
}
SSN_KINDS = [("catalogo", "Sismos de un periodo"), ("recientes", "Sismos de los últimos 7 días"),
             ("fuertes", "Sismos fuertes desde 1900")]
SSN_PROVIDERS = [("auto", "Automático (catálogo oficial si hacen falta sismos chicos o años viejos)"),
                 ("ssn", "Catálogo oficial del SSN (tú resuelves el captcha)"),
                 ("emsc", "EMSC (sin captcha, M≥3)"), ("usgs", "USGS")]
SSN_MAPS = [("", "Sólo el mapa por magnitud"), ("densidad", "Mapa de densidad"), ("estado", "Mapa por estado"),
            ("tiempo", "Mapa por año"), ("perfil", "Perfil de profundidad"), ("grafica", "Gráficas por año y "
                                                                                     "Gutenberg-Richter")]
LEVELS = [("estados", "Estados"), ("municipios", "Municipios"), ("localidades", "Localidades"), ("ageb", "AGEB")]
CENSUS_LEVELS = [("municipios", "Por municipio"), ("localidades", "Por localidad"), ("ageb", "Por AGEB urbana"),
                 ("manzanas", "Por manzana")]


def zone_args(text):
    """Texto de la caja de zona → argumentos: cartas (1:50 000 o 1:250 000) o un estado («México» = todo el país)."""
    from ..core import inegi, marco, usv
    text = (text or "").strip()
    if not text:
        return {}
    codes = inegi.codes_in(text) + list(usv.sheets250_in(text))
    if codes:
        return {"codes": codes}
    if marco.plain(text) in ("mexico", "todo el pais", "todo mexico", "pais", "nacional", "republica mexicana"):
        return {"state": "México"}
    cves = [c for c in marco.states_in(text) if c != "00"]
    if cves:
        return {"state": marco.state(cves[0])["short"]}
    return {"state": text}


def states_list(text):
    from ..core import marco
    cves = [c for c in marco.states_in(text or "") if c != "00"]
    return [marco.state(c)["short"] for c in cves]


class MexicoPages:
    """Arma las páginas y sus acciones dentro de SourcesDialog (usa su qtools, _open, _busy y CARD_QSS)."""

    ABOUT = ABOUT

    def __init__(self, dialog, card_qss, muted, head, fit_summary, md_html):
        self.d = dialog
        self.card_qss = card_qss
        self.muted = muted
        self.head = head
        self.fit = fit_summary
        self.md = md_html
        self.w = {}

    # ------------------------------------------------------------------ armar
    def page(self, spec, head=True):
        key = spec["key"]
        w = self.w[key] = {}
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setSpacing(12)
        if head:
            lay.setContentsMargins(22, 18, 22, 16)
            lay.addLayout(self.head(spec["logo"], tr(spec["name"]), tr(spec["subtitle"])))
        else:
            lay.setContentsMargins(0, 10, 0, 12)
            sub = QLabel(tr(spec["subtitle"]))
            sub.setStyleSheet("color: %s; font-size: 12px;" % self.muted)
            lay.addWidget(sub)
        card = QFrame()
        card.setObjectName("owenMx_" + key)
        card.setStyleSheet(self.card_qss % ("owenMx_" + key))
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(8)
        about = QLabel(tr(self.ABOUT[key]))
        about.setWordWrap(True)
        about.setStyleSheet("color: %s;" % self.muted)
        cl.addWidget(about)
        getattr(self, "_fields_" + key)(cl, w)
        if spec.get("examples"):
            ex = QLabel("<i>%s</i> %s" % (html.escape(tr("También desde el chat:")), " · ".join(
                "«%s»" % html.escape(tr(e)) for e in spec["examples"])))
            ex.setWordWrap(True)
            ex.setStyleSheet("color: %s; font-size: 11px;" % self.muted)
            cl.addWidget(ex)
        row = QHBoxLayout()
        w["btn"] = QPushButton(tr("Descargar"))
        w["btn"].setObjectName("owenPrimary")
        w["btn"].clicked.connect(lambda _=False, k=key: self.download(k))
        row.addWidget(w["btn"])
        if spec.get("list"):
            b_list = QPushButton(tr("Ver lo descargado"))
            _theme.set_class(b_list, "secondary")
            b_list.clicked.connect(lambda _=False, s=spec: self.show_list(s))
            row.addWidget(b_list)
        b_dir = QPushButton(tr("Abrir la carpeta"))
        _theme.set_class(b_dir, "secondary")
        b_dir.clicked.connect(lambda _=False, s=spec: self.open_folder(s))
        row.addWidget(b_dir)
        row.addStretch(1)
        cl.addLayout(row)
        lay.addWidget(card)
        prow = QHBoxLayout()
        w["bar"] = QProgressBar()
        w["bar"].setRange(0, 100)
        w["bar"].hide()
        prow.addWidget(w["bar"], 1)
        w["stop"] = QPushButton(tr("Detener"))
        _theme.set_class(w["stop"], "secondary")
        w["stop"].clicked.connect(self.stop)
        w["stop"].hide()
        prow.addWidget(w["stop"])
        lay.addLayout(prow)
        w["status"] = QLabel()
        w["status"].setWordWrap(True)
        w["status"].setStyleSheet("color: %s;" % self.muted)
        lay.addWidget(w["status"])
        w["out"] = QTextBrowser()
        w["out"].setOpenLinks(False)
        w["out"].anchorClicked.connect(lambda url: self.d._open(url.toLocalFile() if url.isLocalFile()
                                                                 else url.toString()))
        self.fit(w["out"])
        lay.addWidget(w["out"])
        lay.addStretch(1)
        return page

    def _zone(self, cl, w, placeholder):
        r = QHBoxLayout()
        r.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Zona"))))
        w["zone"] = QLineEdit()
        w["zone"].setPlaceholderText(tr(placeholder))
        r.addWidget(w["zone"], 1)
        cl.addLayout(r)
        w["area"] = QCheckBox(tr("Usar la capa activa como área (sus entidades seleccionadas o todas)"))
        cl.addWidget(w["area"])

    def _fields_marco(self, cl, w):
        r = QHBoxLayout()
        r.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Estados"))))
        w["states"] = QLineEdit()
        w["states"].setPlaceholderText(tr("p. ej. Colima, Jalisco (o «todo el país» para los estados)"))
        r.addWidget(w["states"], 1)
        cl.addLayout(r)
        g = QHBoxLayout()
        w["levels"] = []
        for value, label in LEVELS:
            c = QCheckBox(tr(label))
            c.setChecked(value in ("estados", "municipios"))
            c.setProperty("owen_value", value)
            w["levels"].append(c)
            g.addWidget(c)
        g.addStretch(1)
        cl.addLayout(g)

    def _fields_censo(self, cl, w):
        r = QHBoxLayout()
        r.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Estado"))))
        w["states"] = QLineEdit()
        w["states"].setPlaceholderText(tr("p. ej. Colima (hasta 4 estados)"))
        r.addWidget(w["states"], 1)
        w["level"] = QComboBox()
        for value, label in CENSUS_LEVELS:
            w["level"].addItem(tr(label), value)
        r.addWidget(w["level"])
        cl.addLayout(r)
        r2 = QHBoxLayout()
        r2.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Variables"))))
        w["vars"] = QLineEdit()
        w["vars"].setPlaceholderText(tr("p. ej. población, indígena, viviendas sin agua (vacío = las principales)"))
        r2.addWidget(w["vars"], 1)
        cl.addLayout(r2)

    def _fields_cem(self, cl, w):
        self._zone(cl, w, "Cartas (F14B24, F14-6) o un estado")

    def _fields_usv(self, cl, w):
        self._zone(cl, w, "Cartas (F14B24, F14-6) o un estado")

    def _fields_conabio(self, cl, w):
        from ..core import conabio
        self._zone(cl, w, "Cartas (F14B24, F14-6), un estado o «México» para todo el país")
        grid = QGridLayout()
        w["themes"] = []
        for i, key in enumerate(conabio.ORDER):
            c = QCheckBox(tr(conabio.THEME[key]["name"].split(" (")[0]))
            c.setProperty("owen_value", key)
            c.setChecked(key == "anp")
            w["themes"].append(c)
            grid.addWidget(c, i // 2, i % 2)
        cl.addLayout(grid)

    def _fields_ssn(self, cl, w):
        r = QHBoxLayout()
        r.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Qué"))))
        w["kind"] = QComboBox()
        for value, label in SSN_KINDS:
            w["kind"].addItem(tr(label), value)
        r.addWidget(w["kind"], 1)
        cl.addLayout(r)
        r2 = QHBoxLayout()
        r2.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Periodo"))))
        w["start"] = QLineEdit()
        w["start"].setPlaceholderText(tr("desde, p. ej. 2015 o 2017-09-01"))
        r2.addWidget(w["start"], 1)
        w["end"] = QLineEdit()
        w["end"].setPlaceholderText(tr("hasta (vacío = hoy)"))
        r2.addWidget(w["end"], 1)
        r2.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Magnitud mínima"))))
        w["mag"] = QLineEdit()
        w["mag"].setPlaceholderText("4")
        w["mag"].setMaximumWidth(60)
        r2.addWidget(w["mag"])
        cl.addLayout(r2)
        rp = QHBoxLayout()
        rp.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Fuente"))))
        w["provider"] = QComboBox()
        for value, label in SSN_PROVIDERS:
            w["provider"].addItem(tr(label), value)
        rp.addWidget(w["provider"], 1)
        cl.addLayout(rp)
        self._zone(cl, w, "Estados (vacío = todo México), p. ej. Guerrero, Oaxaca")
        r3 = QHBoxLayout()
        r3.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Además"))))
        w["map"] = QComboBox()
        for value, label in SSN_MAPS:
            w["map"].addItem(tr(label), value)
        r3.addWidget(w["map"], 1)
        cl.addLayout(r3)

    # ------------------------------------------------------------------ acciones
    def _args(self, key):
        w = self.w[key]
        if key == "marco":
            text = w["states"].text()
            states = states_list(text)
            if not states and text.strip():
                states = ["00"] if zone_args(text).get("state") == "México" else []
            if not states:
                raise ValueError(tr("Escribe uno o más estados, p. ej. «Colima, Jalisco»."))
            levels = [c.property("owen_value") for c in w["levels"] if c.isChecked()] or ["estados"]
            return "download_marco_geo", {"states": states, "levels": levels, "load": True}
        if key == "censo":
            states = states_list(w["states"].text())
            if not states:
                raise ValueError(tr("Escribe el estado, p. ej. «Colima»."))
            args = {"states": states, "level": w["level"].currentData(), "load": True}
            if w["vars"].text().strip():
                args["variables"] = [v.strip() for v in w["vars"].text().split(",") if v.strip()]
            return "download_census", args
        if key == "ssn":
            args = {"kind": w["kind"].currentData(), "load": True}
            if w["provider"].currentData() != "auto":
                args["provider"] = w["provider"].currentData()
            if w["start"].text().strip():
                args["start"] = w["start"].text().strip()
            if w["end"].text().strip():
                args["end"] = w["end"].text().strip()
            if w["mag"].text().strip():
                try:
                    args["min_mag"] = float(w["mag"].text().replace(",", "."))
                except ValueError:
                    raise ValueError(tr("La magnitud mínima debe ser un número, p. ej. 4 o 4.5."))
            if w["area"].isChecked():
                from qgis.utils import iface
                lyr = iface.activeLayer() if iface else None
                if lyr is None:
                    raise ValueError(tr("Elige primero en el panel de capas la capa del área."))
                args["area"] = lyr.name()
            elif w["zone"].text().strip():
                states = states_list(w["zone"].text())
                if not states:
                    raise ValueError(tr("No reconozco el estado; escribe p. ej. «Guerrero, Oaxaca»."))
                args["states"] = states
            return "download_ssn_quakes", args
        tool = {"cem": "download_cem", "usv": "download_land_use", "conabio": "download_conabio"}[key]
        args = {"load": True}
        if w["area"].isChecked():
            from qgis.utils import iface
            lyr = iface.activeLayer() if iface else None
            if lyr is None:
                raise ValueError(tr("Elige primero en el panel de capas la capa del área."))
            args["area"] = lyr.name()
        else:
            zone = zone_args(w["zone"].text())
            if not zone:
                raise ValueError(tr("Escribe la zona (cartas o un estado) o marca «Usar la capa activa»."))
            if key == "cem" and zone.get("state") == "México":
                raise ValueError(tr("El CEM se recorta por carta, estado o área, no de todo el país."))
            args.update(zone)
        if key == "conabio":
            args["themes"] = [c.property("owen_value") for c in w["themes"] if c.isChecked()]
            if not args["themes"]:
                raise ValueError(tr("Marca al menos una capa de CONABIO."))
        return tool, args

    def download(self, key):
        d = self.d
        w = self.w[key]
        if d._busy:
            return
        if d.qtools is None:
            w["status"].setText(tr("Abre Owen primero (el botón del búho) y vuelve a intentarlo."))
            return
        try:
            tool, args = self._args(key)
        except ValueError as exc:
            w["status"].setText(str(exc))
            return
        from ..tools import background
        from ..tools.source_tools import ask_download_dir
        if not ask_download_dir(d):
            return
        d._busy = True
        w["btn"].setEnabled(False)
        w["bar"].setValue(0)
        w["bar"].show()
        w["stop"].show()
        w["status"].setText(tr("Trabajando…"))
        background.reset_cancel()
        old = getattr(background, "_listener", None)

        def listen(pct, msg):
            w["bar"].setValue(int(max(0, min(100, pct))))
            if msg:
                w["status"].setText(msg)
            if old is not None:
                try:
                    old(pct, msg)
                except Exception:  # noqa: BLE001
                    pass
        background.set_progress_listener(listen)
        try:
            res = d.qtools.registry.execute(tool, args)
            msg = res.get("message", "")
            if key == "ssn" and res.get("layers") and w["map"].currentData():
                more = d.qtools.registry.execute("make_quake_map", {"kind": w["map"].currentData()})
                msg = more.get("message", "") + "\n\n" + msg
            w["out"].setHtml(self.md(msg))
            w["status"].setText(tr("Listo."))
        except Exception as exc:  # noqa: BLE001 - el mensaje de la herramienta ya es claro
            w["out"].setHtml(self.md(str(exc)))
            w["status"].setText(tr("No se pudo completar."))
        finally:
            background.set_progress_listener(old)
            background.reset_cancel()
            d._busy = False
            w["btn"].setEnabled(True)
            w["bar"].hide()
            w["stop"].hide()

    def stop(self):
        from ..tools import background
        background.cancel_current()
        for w in self.w.values():
            if w.get("stop") is not None and w["stop"].isVisible():
                w["status"].setText(tr("Deteniendo…"))

    def show_list(self, spec):
        w = self.w[spec["key"]]
        if self.d.qtools is None:
            w["status"].setText(tr("Abre Owen primero (el botón del búho) y vuelve a intentarlo."))
            return
        try:
            res = self.d.qtools.registry.execute(spec["list"], {})
            w["out"].setHtml(self.md(res.get("message", "")))
        except Exception as exc:  # noqa: BLE001
            w["out"].setHtml(self.md(str(exc)))

    def open_folder(self, spec):
        from ..core import settings
        root = settings.download_dir()
        if not root:
            self.w[spec["key"]]["status"].setText(tr("Todavía no eliges la carpeta de descargas."))
            return
        names = spec["folder"] if isinstance(spec["folder"], (list, tuple)) else [spec["folder"]]
        folders = [os.path.join(root, n) for n in names if os.path.isdir(os.path.join(root, n))]
        self.d._open(folders[0] if folders else root)
