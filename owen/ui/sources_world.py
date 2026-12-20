"""Páginas de «Fuentes de datos» para las fuentes que antes sólo se pedían en el chat: peligros de México
(CENAPRED · RMGIR), censos de Brasil, Chile y Colombia, relieve e imágenes de todo el mundo (Copernicus DEM,
WorldCover, Sentinel-2) y mapas abiertos (OpenStreetMap, GBIF, áreas protegidas WDPA).

Usan el mismo armado que las páginas de México (MexicoPages): una tarjeta con lo que se pide, «Descargar» y
«Abrir la carpeta». Llaman a las mismas herramientas que el chat, así que el resultado es idéntico.
"""

import html

from qgis.PyQt.QtWidgets import QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QWidget

from ..core.i18n import tr
from .sources_mexico import MexicoPages, states_list

PAGES = [
    {"key": "cenapred", "name": "Peligros de México", "tag": "CENAPRED · ciclones, frío, granizo, sequía",
     "logo": "cenapred", "subtitle": "CENAPRED · indicadores municipales de la RMGIR",
     "folder": "RMGIR_Owen",
     "examples": ["peligro por ciclones en Reynosa", "atlas de riesgos del municipio de Colima"]},
    {"key": "censos", "name": "Censos de otros países", "tag": "Brasil, Chile y Colombia",
     "logo": "censos", "subtitle": "IBGE 2022 · INE Chile 2024 · DANE 2018",
     "folder": "", "examples": ["población por municipio del estado 35 de Brasil",
                                "densidad de población por comuna de Chile"]},
    {"key": "mundo", "name": "Relieve e imágenes del mundo", "tag": "Copernicus DEM, WorldCover, Sentinel-2",
     "logo": "mundo", "subtitle": "Copernicus (ESA) · sin cuenta ni clave",
     "folder": "Mundo_Raster",
     "examples": ["descarga el MDE de Copernicus de Colima", "imagen Sentinel-2 de la F14B24 de enero de 2025",
                  "clima de WorldClim en la capa activa"]},
    {"key": "abiertos", "name": "Mapas abiertos y biodiversidad", "tag": "OpenStreetMap, GBIF, áreas protegidas",
     "logo": "abiertos", "subtitle": "OpenStreetMap · GBIF · WDPA (Protected Planet)",
     "folder": ["OSM_Owen", "GBIF_Owen"],
     "examples": ["calles y escuelas de OpenStreetMap en la capa activa", "registros de aves de GBIF en mi área",
                  "cuántas especies hay por celda de 1 km"]},
]

ABOUT = dict(MexicoPages.ABOUT)
ABOUT.update({
    "cenapred": "Indicadores históricos por municipio de la Red Mesoamericana de Gestión Integral de Riesgos "
                "(CENAPRED). Llegan como capas por tema. No describen el peligro actual ni identifican predios.",
    "censos": "Población censada por unidad territorial, ya unida a sus polígonos y coloreada. Sin código se baja "
              "todo el país en el nivel más alto; para niveles más chicos pon el código de la unidad superior "
              "(p. ej. 35 = São Paulo, 13 = región Metropolitana de Chile, 05 = Antioquia).",
    "mundo": "Recortes en UTM de cualquier parte del mundo. Relieve de 30 m (con sombreado), cobertura del suelo de "
             "10 m en 11 clases o una imagen Sentinel-2 de 10 m con la menor nubosidad del periodo. Hasta unos "
             "36 000 km² de relieve o 4 000 km² de imagen y cobertura.",
    "abiertos": "Calles, edificios, escuelas, hospitales y ríos de OpenStreetMap (zonas de hasta unos 10 × 10 km); "
                "registros de especies de GBIF por taxón o área; áreas protegidas de cualquier país desde una capa "
                "WDPA que ya tengas cargada (se baja con cuenta en protectedplanet.net).",
})

WORLD_PRODUCTS = [("copernicus_dem", "Relieve · Copernicus DEM, 30 m"), ("worldcover", "Cobertura del suelo · "
                  "WorldCover, 10 m"), ("sentinel2", "Imagen · Sentinel-2, 10 m")]
OPEN_KINDS = [("osm", "OpenStreetMap"), ("gbif", "Especies · GBIF"), ("wdpa", "Áreas protegidas · WDPA local")]
OSM_THEMES = [("calles", "Calles"), ("edificios", "Edificios"), ("escuelas", "Escuelas"),
              ("hospitales", "Hospitales"), ("rios", "Ríos")]
HAZARDS = [("ciclones", "Ciclones"), ("frio", "Frío"), ("nevadas", "Nevadas"), ("granizo", "Granizo"),
           ("sequia", "Sequía")]
CENSUS = {
    "br": ("Brasil", [("estados", "Estados"), ("municipios", "Municipios (código del estado)"),
                      ("sectores", "Sectores censales (código del municipio, 7 dígitos)")],
           [("poblacion", "Población"), ("densidad", "Densidad"), ("area", "Superficie"),
            ("viviendas", "Viviendas (sólo sectores)")]),
    "cl": ("Chile", [("regiones", "Regiones"), ("comunas", "Comunas (código de la región)"),
                     ("zonas", "Zonas (código de la comuna)"), ("manzanas", "Manzanas (código de la comuna)")],
           [("poblacion", "Población"), ("hombres", "Hombres"), ("mujeres", "Mujeres")]),
    "co": ("Colombia", [("departamentos", "Departamentos"), ("municipios", "Municipios (código del departamento)"),
                        ("manzanas", "Manzanas (código del municipio)")],
           [("poblacion", "Población"), ("viviendas", "Viviendas"), ("hombres", "Hombres"), ("mujeres", "Mujeres")]),
}


def world_zone(text):
    """Caja de zona de «Relieve e imágenes del mundo» → una carta 1:50 000, un estado de México o un país."""
    from ..core import inegi, marco
    text = (text or "").strip()
    if not text:
        return {}
    codes = inegi.codes_in(text)
    if len(codes) > 1:
        raise ValueError(tr("Escribe una sola carta, p. ej. «F14B24»."))
    if codes:
        return {"codes": codes}
    states = states_list(text)
    if states and marco.plain(text) not in ("mexico", "todo mexico"):
        return {"state": states[0]}
    return {"country": text}


def _row(label, *widgets):
    r = QHBoxLayout()
    r.addWidget(QLabel("<b>%s</b>" % html.escape(tr(label))))
    for wid in widgets:
        r.addWidget(wid, 1 if isinstance(wid, (QLineEdit, QComboBox)) else 0)
    return r


def _boxed(layout):
    box = QWidget()
    layout.setContentsMargins(0, 0, 0, 0)
    box.setLayout(layout)
    return box


def _checks(cl, w, name, items, checked):
    grid = QGridLayout()
    w[name] = []
    for i, (value, label) in enumerate(items):
        c = QCheckBox(tr(label))
        c.setProperty("owen_value", value)
        c.setChecked(value in checked)
        w[name].append(c)
        grid.addWidget(c, i // 3, i % 3)
    return grid


def _active_layer():
    from qgis.utils import iface
    lyr = iface.activeLayer() if iface else None
    if lyr is None:
        raise ValueError(tr("Elige primero en el panel de capas la capa del área."))
    return lyr.name()


class WorldPages(MexicoPages):
    ABOUT = ABOUT

    # ------------------------------------------------------------------ campos
    def _fields_cenapred(self, cl, w):
        w["mun"] = QLineEdit()
        w["mun"].setPlaceholderText(tr("p. ej. Reynosa o 28032"))
        w["state"] = QLineEdit()
        w["state"].setPlaceholderText(tr("p. ej. Tamaulipas (solo = todo el estado)"))
        cl.addLayout(_row("Municipio", w["mun"]))
        cl.addLayout(_row("Estado", w["state"]))
        w["area"] = QCheckBox(tr("Usar la capa activa como área (sus entidades seleccionadas o todas)"))
        cl.addWidget(w["area"])
        cl.addLayout(_checks(cl, w, "themes", HAZARDS, [k for k, _ in HAZARDS]))

    def _fields_censos(self, cl, w):
        w["country"] = QComboBox()
        for key, (name, _, _) in CENSUS.items():
            w["country"].addItem(tr(name), key)
        w["level"] = QComboBox()
        w["variable"] = QComboBox()
        w["code"] = QLineEdit()
        w["code"].setPlaceholderText(tr("código de la unidad superior (vacío = todo el país)"))
        cl.addLayout(_row("País", w["country"], w["level"]))
        cl.addLayout(_row("Código", w["code"]))
        cl.addLayout(_row("Variable", w["variable"]))

        def fill():
            _, levels, variables = CENSUS[w["country"].currentData()]
            for combo, items in ((w["level"], levels), (w["variable"], variables)):
                combo.clear()
                for value, label in items:
                    combo.addItem(tr(label), value)
        w["country"].currentIndexChanged.connect(lambda _=0: fill())
        fill()

    def _fields_mundo(self, cl, w):
        w["product"] = QComboBox()
        for value, label in WORLD_PRODUCTS:
            w["product"].addItem(tr(label), value)
        cl.addLayout(_row("Qué", w["product"]))
        w["zone"] = QLineEdit()
        w["zone"].setPlaceholderText(tr("Una carta (F14B24), un estado de México o un país (p. ej. Costa Rica, CRI)"))
        cl.addLayout(_row("Zona", w["zone"]))
        w["area"] = QCheckBox(tr("Usar la capa activa como área (sus entidades seleccionadas o todas)"))
        cl.addWidget(w["area"])
        w["start"] = QLineEdit()
        w["start"].setPlaceholderText(tr("desde, p. ej. 2025-01-01"))
        w["end"] = QLineEdit()
        w["end"].setPlaceholderText(tr("hasta (vacío = un mes)"))
        w["cloud"] = QLineEdit()
        w["cloud"].setPlaceholderText("20")
        w["cloud"].setMaximumWidth(60)
        dates = _row("Periodo", w["start"], w["end"])
        dates.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Nubes máx. %"))))
        dates.addWidget(w["cloud"])
        w["dates"] = _boxed(dates)
        cl.addWidget(w["dates"])

        def sync():
            w["dates"].setVisible(w["product"].currentData() == "sentinel2")
        w["product"].currentIndexChanged.connect(lambda _=0: sync())
        sync()

    def _fields_abiertos(self, cl, w):
        w["kind"] = QComboBox()
        for value, label in OPEN_KINDS:
            w["kind"].addItem(tr(label), value)
        cl.addLayout(_row("Qué", w["kind"]))
        w["area"] = QCheckBox(tr("Usar la capa activa como área (sus entidades seleccionadas o todas)"))
        w["area"].setChecked(True)
        cl.addWidget(w["area"])
        w["osm"] = QWidget()
        osm = _checks(cl, w, "themes", OSM_THEMES, ["calles"])
        osm.setContentsMargins(0, 0, 0, 0)
        w["osm"].setLayout(osm)
        cl.addWidget(w["osm"])
        w["taxon"] = QLineEdit()
        w["taxon"].setPlaceholderText(tr("p. ej. aves, Quercus, Panthera onca (vacío = todo en el área)"))
        w["limit"] = QLineEdit()
        w["limit"].setPlaceholderText("900")
        w["limit"].setMaximumWidth(70)
        gb = _row("Taxón", w["taxon"])
        gb.addWidget(QLabel("<b>%s</b>" % html.escape(tr("Máximo"))))
        gb.addWidget(w["limit"])
        w["gbif"] = _boxed(gb)
        cl.addWidget(w["gbif"])
        w["layer"] = QLineEdit()
        w["layer"].setPlaceholderText(tr("capa WDPA cargada (vacío = la que diga WDPA en su nombre)"))
        w["iso3"] = QLineEdit()
        w["iso3"].setPlaceholderText(tr("país ISO3, p. ej. CRI"))
        w["iso3"].setMaximumWidth(150)
        wd = _row("Capa", w["layer"])
        wd.addWidget(w["iso3"])
        w["wdpa"] = _boxed(wd)
        cl.addWidget(w["wdpa"])

        def sync():
            kind = w["kind"].currentData()
            for name in ("osm", "gbif", "wdpa"):
                w[name].setVisible(name == kind)
            w["area"].setChecked(kind == "osm" or (w["area"].isChecked() and kind != "wdpa"))
        w["kind"].currentIndexChanged.connect(lambda _=0: sync())
        sync()

    # ------------------------------------------------------------------ argumentos
    def _args(self, key):
        w = self.w.get(key, {})
        if key == "cenapred":
            args = {"load": True, "themes": [c.property("owen_value") for c in w["themes"] if c.isChecked()]}
            if not args["themes"]:
                raise ValueError(tr("Marca al menos un tema."))
            if w["area"].isChecked():
                args["area"] = _active_layer()
            else:
                mun, state = w["mun"].text().strip(), w["state"].text().strip()
                if not (mun or state):
                    raise ValueError(tr("Escribe el municipio o el estado, o marca «Usar la capa activa»."))
                if mun:
                    args["municipality"] = mun
                if state:
                    args["state"] = (states_list(state) or [state])[0]
            return "download_mx_hazards", args
        if key == "censos":
            code = w["code"].text().strip()
            args = {"country": w["country"].currentData(), "level": w["level"].currentData(),
                    "variable": w["variable"].currentData(), "load": True}
            if code:
                args["code"] = code
            return "download_census_country", args
        if key == "mundo":
            product = w["product"].currentData()
            args = {"load": True}
            if w["area"].isChecked():
                args["area"] = _active_layer()
            else:
                zone = world_zone(w["zone"].text())
                if not zone:
                    raise ValueError(tr("Escribe la zona (una carta, un estado o un país) o marca «Usar la capa "
                                        "activa»."))
                args.update(zone)
            if product == "sentinel2":
                if not w["start"].text().strip():
                    raise ValueError(tr("Escribe la fecha de inicio, p. ej. 2025-01-01."))
                args["start"] = w["start"].text().strip()
                if w["end"].text().strip():
                    args["end"] = w["end"].text().strip()
                if w["cloud"].text().strip():
                    try:
                        args["max_cloud"] = float(w["cloud"].text().replace(",", "."))
                    except ValueError:
                        raise ValueError(tr("Las nubes máximas deben ser un número, p. ej. 20."))
            return "download_" + product, args
        if key == "abiertos":
            kind = w["kind"].currentData()
            if kind == "osm":
                themes = [c.property("owen_value") for c in w["themes"] if c.isChecked()]
                if not themes:
                    raise ValueError(tr("Marca al menos un tema de OpenStreetMap."))
                if not w["area"].isChecked():
                    raise ValueError(tr("OpenStreetMap necesita un área: marca «Usar la capa activa»."))
                return "download_osm", {"area": _active_layer(), "themes": themes, "load": True}
            if kind == "gbif":
                args = {"source": "gbif", "load": True}
                if w["taxon"].text().strip():
                    args["taxon"] = w["taxon"].text().strip()
                if w["area"].isChecked():
                    args["area"] = _active_layer()
                if not (args.get("taxon") or args.get("area")):
                    raise ValueError(tr("Escribe un taxón o marca «Usar la capa activa»."))
                if w["limit"].text().strip():
                    try:
                        args["limit"] = int(w["limit"].text().strip())
                    except ValueError:
                        raise ValueError(tr("El máximo debe ser un número entero, p. ej. 900."))
                return "download_biodiversity", args
            layer = w["layer"].text().strip() or self._wdpa_layer()
            if not layer:
                raise ValueError(tr("Carga primero la capa WDPA (protectedplanet.net) o escribe su nombre."))
            args = {"source": "areas_protegidas", "layer": layer, "load": True}
            if w["iso3"].text().strip():
                args["country"] = w["iso3"].text().strip().upper()
            elif w["area"].isChecked():
                args["area"] = _active_layer()
            else:
                raise ValueError(tr("Escribe el país (ISO3, p. ej. CRI) o marca «Usar la capa activa»."))
            return "download_biodiversity", args
        return super()._args(key)

    @staticmethod
    def _wdpa_layer():
        from qgis.core import QgsProject
        for lyr in QgsProject.instance().mapLayers().values():
            if "wdpa" in lyr.name().lower():
                return lyr.name()
        return ""
