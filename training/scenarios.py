"""Proyectos QGIS ficticios y realistas para generar ejemplos de entrenamiento."""

import random
import uuid

# ----------------------------------------------------------------- catálogos
ESTADOS = [
    ("Aguascalientes", "Centro"), ("Baja California", "Noroeste"), ("Baja California Sur", "Noroeste"),
    ("Campeche", "Sureste"), ("Coahuila de Zaragoza", "Noreste"), ("Colima", "Occidente"),
    ("Chiapas", "Sur"), ("Chihuahua", "Norte"), ("Ciudad de México", "Centro"), ("Durango", "Norte"),
    ("Guanajuato", "Centro"), ("Guerrero", "Sur"), ("Hidalgo", "Centro"), ("Jalisco", "Occidente"),
    ("México", "Centro"), ("Michoacán de Ocampo", "Occidente"), ("Morelos", "Centro"), ("Nayarit", "Occidente"),
    ("Nuevo León", "Noreste"), ("Oaxaca", "Sur"), ("Puebla", "Centro"), ("Querétaro", "Centro"),
    ("Quintana Roo", "Sureste"), ("San Luis Potosí", "Centro"), ("Sinaloa", "Noroeste"), ("Sonora", "Noroeste"),
    ("Tabasco", "Sureste"), ("Tamaulipas", "Noreste"), ("Tlaxcala", "Centro"),
    ("Veracruz de Ignacio de la Llave", "Sureste"), ("Yucatán", "Sureste"), ("Zacatecas", "Norte"),
]
MUNICIPIOS = [
    "Guadalajara", "Zapopan", "Monterrey", "San Pedro Garza García", "Puebla", "León", "Tijuana", "Mexicali",
    "Mérida", "Cancún", "Benito Juárez", "Querétaro", "Morelia", "Oaxaca de Juárez", "Toluca", "Naucalpan de Juárez",
    "Ecatepec de Morelos", "Chihuahua", "Juárez", "Hermosillo", "Culiacán", "Mazatlán", "Saltillo", "Torreón",
    "Aguascalientes", "San Luis Potosí", "Tuxtla Gutiérrez", "Villahermosa", "Xalapa", "Veracruz", "Acapulco de Juárez",
    "Cuernavaca", "Pachuca de Soto", "Tlaxcala", "Durango", "Zacatecas", "Tepic", "Colima", "La Paz", "Campeche",
    "Reynosa", "Matamoros", "Nuevo Laredo", "Tampico", "Ciudad Victoria", "Celaya", "Irapuato", "Uruapan",
]
PAISES = [
    ("Mexico", "MEX", "North America"), ("United States of America", "USA", "North America"),
    ("Canada", "CAN", "North America"), ("Guatemala", "GTM", "North America"), ("Belize", "BLZ", "North America"),
    ("Honduras", "HND", "North America"), ("El Salvador", "SLV", "North America"), ("Nicaragua", "NIC", "North America"),
    ("Costa Rica", "CRI", "North America"), ("Panama", "PAN", "North America"), ("Cuba", "CUB", "North America"),
    ("Colombia", "COL", "South America"), ("Venezuela", "VEN", "South America"), ("Brazil", "BRA", "South America"),
    ("Argentina", "ARG", "South America"), ("Chile", "CHL", "South America"), ("Peru", "PER", "South America"),
    ("Ecuador", "ECU", "South America"), ("Bolivia", "BOL", "South America"), ("Spain", "ESP", "Europe"),
    ("France", "FRA", "Europe"), ("Germany", "DEU", "Europe"), ("Italy", "ITA", "Europe"), ("Morocco", "MAR", "Africa"),
    ("Japan", "JPN", "Asia"), ("China", "CHN", "Asia"), ("India", "IND", "Asia"), ("Australia", "AUS", "Oceania"),
]
PAISES_ES = {"Mexico": "México", "United States of America": "Estados Unidos", "Canada": "Canadá",
             "Brazil": "Brasil", "Spain": "España", "France": "Francia", "Germany": "Alemania",
             "Italy": "Italia", "Peru": "Perú", "Panama": "Panamá", "Belize": "Belice", "Japan": "Japón",
             "Morocco": "Marruecos"}
RIOS = ["Río Bravo", "Río Lerma", "Río Santiago", "Río Balsas", "Río Grijalva", "Río Usumacinta", "Río Pánuco",
        "Río Papaloapan", "Río Yaqui", "Río Fuerte", "Río Conchos", "Río Nazas"]
ESCUELAS = ["Escuela Primaria Benito Juárez", "Secundaria Técnica 15", "Primaria Miguel Hidalgo",
            "Colegio Cervantes", "Escuela Normal Superior", "Primaria Emiliano Zapata", "Secundaria General 3",
            "Preparatoria 2", "Jardín de Niños Gabriela Mistral", "Primaria Josefa Ortiz de Domínguez"]
HOSPITALES = ["Hospital General", "Hospital Civil", "Clínica IMSS 46", "Hospital Ángeles", "Cruz Roja",
              "Hospital Regional ISSSTE", "Centro de Salud Urbano"]
CARTAS = ["F14C14", "F14C15", "F14D21", "E14A39", "E14B31", "F13D12", "G14C66", "E15C82"]

# ------------------------------------------------------- plantillas de capas
LAYER_TEMPLATES = {
    "estados": {
        "names": ["Estados de Mexico", "Estados", "estados", "Entidades federativas", "ENT_2020", "00ent",
                  "Division estatal", "entidades"],
        "geometry": "MultiPolygon",
        "fields": {"name": ["NOMGEO", "NOM_ENT", "NOMBRE", "ESTADO", "nom_ent"], "key": ["CVE_ENT", "CVEGEO"],
                   "pop": ["POB2020", "POBTOT", "POBLACION", "pob_total"], "region": ["REGION", "ZONA"]},
        "values": [e[0] for e in ESTADOS], "count": 32,
    },
    "municipios": {
        "names": ["Municipios", "municipios", "MUN_2020", "00mun", "Municipios de Mexico", "mun"],
        "geometry": "MultiPolygon",
        "fields": {"name": ["NOMGEO", "NOM_MUN", "NOMBRE", "MUNICIPIO"], "key": ["CVEGEO", "CVE_MUN"],
                   "pop": ["POBTOT", "POB2020", "POBLACION"], "area": ["AREA_KM2", "SUP_KM2"]},
        "values": MUNICIPIOS, "count": 2469,
    },
    "paises": {
        "names": ["Paises", "países", "World countries", "ne_10m_admin_0_countries", "Mundo", "countries"],
        "geometry": "MultiPolygon",
        "fields": {"name": ["NAME", "ADMIN", "NAME_LONG", "NOMBRE"], "key": ["ISO_A3", "ADM0_A3"],
                   "pop": ["POP_EST", "POBLACION"], "region": ["CONTINENT", "REGION_UN"]},
        "values": [p[0] for p in PAISES], "count": 258,
    },
    "rios": {
        "names": ["Rios", "ríos", "Hidrografia", "rios_principales", "Red hidrografica", "Rios_INEGI_2020"],
        "geometry": "MultiLineString",
        "fields": {"name": ["NOMBRE", "NAME", "RIO"], "key": ["ID"], "length": ["LONG_KM", "LONGITUD"]},
        "values": RIOS, "count": 412,
    },
    "carreteras": {
        "names": ["Carreteras", "red vial", "Vias de comunicacion", "carreteras_federales"],
        "geometry": "MultiLineString",
        "fields": {"name": ["NOMBRE", "NOM_CARR"], "type": ["TIPO", "TIPO_VIAL"], "key": ["ID"]},
        "values": ["México-Querétaro", "México-Puebla", "Guadalajara-Colima", "Monterrey-Saltillo"],
        "count": 1830,
    },
    "escuelas": {
        "names": ["Escuelas", "escuelas", "Planteles educativos", "escuelas_2023", "Escuelas primarias"],
        "geometry": "Point",
        "fields": {"name": ["NOMBRE", "NOM_ESC", "NOMBRE_CT"], "type": ["NIVEL", "TIPO"], "key": ["CCT", "CLAVE"]},
        "values": ESCUELAS, "count": 856,
    },
    "hospitales": {
        "names": ["Hospitales", "hospitales", "Unidades medicas", "Salud"],
        "geometry": "Point",
        "fields": {"name": ["NOMBRE", "NOM_UNIDAD"], "type": ["TIPO", "INSTITUCION"], "key": ["CLUES"]},
        "values": HOSPITALES, "count": 143,
    },
    "cartas": {
        "names": ["Indice de Cartas 1:50,000", "Cartas 50k", "indice_cartas"],
        "geometry": "MultiPolygon",
        "fields": {"name": ["CLAVE", "CVE_CARTA"], "key": ["ID"], "nombre_carta": ["NOMBRE"]},
        "values": CARTAS, "count": 2312,
    },
}

LAYER_TEMPLATES.update({
    "cuenca": {"names": ["Cuenca Rio Lerma", "Subcuenca", "Cuenca de estudio", "microcuenca", "Area de estudio"],
               "geometry": "MultiPolygon", "fields": {"name": ["NOMBRE", "CUENCA"], "key": ["ID"]},
               "values": ["Río Lerma", "Río Balsas", "Río Pánuco"], "count": 1},
    "usv": {"names": ["USV Serie VII", "Uso de suelo y vegetacion", "usv_250k", "Cobertura del suelo"],
            "geometry": "MultiPolygon", "fields": {"type": ["DESCRIPCIO", "TIP_INFO", "USO"], "key": ["CVE_UNION"]},
            "values": ["Agricultura de temporal", "Bosque de pino", "Pastizal inducido", "Selva baja caducifolia"],
            "count": 4200},
    "localidades": {"names": ["Localidades", "localidades_rurales", "Localidades 2020", "LOC_RUR_2020"], "geometry": "Point",
                    "fields": {"name": ["NOMGEO", "NOM_LOC"], "pop": ["POBTOT"], "key": ["CVEGEO"]},
                    "values": ["San Juan", "La Loma", "El Puente", "Santa Cruz"], "count": 850},
})

TABLES = [("poblacion_2020", ["POBTOT", "POBFEM", "POBMAS"]), ("censo_viviendas", ["VIVTOT", "TVIVHAB"]),
          ("datos_coneval", ["POBREZA", "POBREZA_EX"]), ("indicadores.csv", ["IDH", "ESCOLARIDAD"]),
          ("Hoja1", ["VALOR", "CATEGORIA"]), ("marginacion_2020", ["IM_2020", "GM_2020"])]

GEOGRAPHIC = ["EPSG:4326", "EPSG:4326", "EPSG:6365"]
PROJECTED = ["EPSG:6372", "EPSG:6372", "EPSG:32614", "EPSG:32613", "EPSG:3857"]
LAYOUT_NAMES = ["Mapa", "Layout 1", "Composición 1", "Mapa Final", "Lámina 1", "Diseño 1", "Mapa de ubicación"]
PAGES = [("carta", 279.4, 215.9), ("A4", 297.0, 210.0), ("A3", 420.0, 297.0), ("carta", 215.9, 279.4)]


def _layer_id(name, rng):
    slug = "".join(c if c.isalnum() else "_" for c in name)[:24]
    return "%s_%s" % (slug, uuid.UUID(int=rng.getrandbits(128)).hex[:8])


class Layer:
    def __init__(self, kind, rng, name=None, crs=None):
        tpl = LAYER_TEMPLATES[kind]
        self.kind = kind
        self.name = name or rng.choice(tpl["names"])
        self.id = _layer_id(self.name, rng)
        self.geometry = tpl["geometry"]
        self.crs = crs or rng.choice(GEOGRAPHIC + PROJECTED)
        self.fields = []  # [(nombre, tipo, rol)]
        for role, options in tpl["fields"].items():
            ftype = "Integer64" if role in ("pop",) else "Real" if role in ("area", "length") else "String"
            self.fields.append((rng.choice(options), ftype, role))
        rng.shuffle(self.fields)
        self.values = list(tpl["values"])
        self.count = tpl["count"] if len(self.values) < tpl["count"] else len(self.values)
        self.visible = rng.random() > 0.1

    @property
    def geographic(self):
        return self.crs in GEOGRAPHIC

    def field(self, role):
        for name, _t, r in self.fields:
            if r == role:
                return name
        return None

    def string_fields(self):
        return [n for n, t, _r in self.fields if t == "String"]

    def numeric_fields(self):
        return [n for n, t, _r in self.fields if t != "String"]

    def describe(self):
        fields = ", ".join("%s:%s" % (n, t) for n, t, _r in self.fields)
        return "- %s [id=%s] vector/%s, SRC %s, %s, %d entidades, campos: %s" % (
            self.name, self.id, self.geometry, self.crs, "visible" if self.visible else "oculta", self.count, fields)


IMAGES = [("S2_2024", 12, 8, 4), ("Sentinel2_L2A", 12, 8, 4), ("sentinel_2_julio", 13, 8, 4),
          ("Landsat8_OLI", 7, 5, 4), ("LC09_2023", 7, 5, 4), ("landsat9_mosaico", 11, 5, 4),
          ("ortomosaico_multiespectral", 5, 5, 3), ("imagen_planet", 4, 4, 3)]  # (nombre, bandas, NIR, rojo)


class TableLayer:
    """Tabla sin geometría (CSV, Excel) con una clave en común con otra capa."""
    kind = "tabla"
    geometry = "NoGeometry"
    geographic = False

    def __init__(self, rng, key):
        self.name, data = rng.choice(TABLES)
        self.id = _layer_id(self.name, rng)
        self.crs = "EPSG:4326"
        self.key = key
        self.fields = [(key, "String", "key")] + [(f, "Integer64" if rng.random() < 0.7 else "Real", "data")
                                                   for f in data]
        self.values = []
        self.count = rng.choice([32, 2469, 570, 125])
        self.visible = True

    def field(self, role):
        return next((n for n, _t, r in self.fields if r == role), None)

    def string_fields(self):
        return [n for n, t, _r in self.fields if t == "String"]

    def numeric_fields(self):
        return [n for n, t, _r in self.fields if t != "String"]

    def describe(self):
        fields = ", ".join("%s:%s" % (n, t) for n, t, _r in self.fields)
        return "- %s [id=%s] vector/NoGeometry, SRC ?, visible, %d entidades, campos: %s" % (
            self.name, self.id, self.count, fields)


class RasterLayer:
    kind = "dem"
    bands = 1

    def __init__(self, rng):
        self.name = rng.choice(["DEM", "MDE 15m", "Elevacion", "srtm_mexico", "CEM_3"])
        self.id = _layer_id(self.name, rng)
        self.crs = rng.choice(PROJECTED[:3])
        self.visible = True
        self.count = 0
        self.fields = []
        self.values = []
        self.geometry = None
        self.geographic = False

    def describe(self):
        return "- %s [id=%s] raster, SRC %s, %s, %d banda%s" % (self.name, self.id, self.crs, "visible", self.bands,
                                                                "" if self.bands == 1 else "s")


class ImageLayer(RasterLayer):
    """Imagen satelital multibanda (para NDVI y calculadora ráster)."""
    kind = "image"

    def __init__(self, rng):
        RasterLayer.__init__(self, rng)
        self.name, self.bands, self.nir, self.red = rng.choice(IMAGES)
        self.id = _layer_id(self.name, rng)


class Layout:
    def __init__(self, rng, name=None):
        self.name = name or rng.choice(LAYOUT_NAMES)
        page = rng.choice(PAGES)
        self.size, self.w, self.h = page
        self.guides = rng.choice([0, 0, 0, 4, 8])

    def describe(self):
        return "- layout '%s': 1 página(s), %.1f x %.1f mm, %d guías" % (self.name, self.w, self.h, self.guides)


class Project:
    def __init__(self, rng, kinds=None, layouts=None, raster=None):
        self.rng = rng
        kinds = kinds or rng.sample(list(LAYER_TEMPLATES), rng.randint(1, 4))
        self.layers = [Layer(k, rng) for k in kinds]
        if raster or (raster is None and rng.random() < 0.15):
            self.layers.append(RasterLayer(rng))
        rng.shuffle(self.layers)
        n_layouts = rng.choice([0, 0, 1, 1, 1, 2]) if layouts is None else layouts
        names = rng.sample(LAYOUT_NAMES, n_layouts)
        self.layouts = [Layout(rng, n) for n in names]
        self.map_crs = rng.choice([l.crs for l in self.layers] or ["EPSG:4326"])
        self.active = rng.choice(self.layers) if self.layers and rng.random() < 0.7 else None
        n_views = rng.choice([1, 1, 1, 2, 3])
        view_names = ["Mapa principal"] + rng.sample(["Mapa 2", "Mapa 3", "Vista norte", "Detalle", "Ubicación"],
                                                     n_views - 1)
        self.views = []
        for i, name in enumerate(view_names):
            visible = [l.name for l in self.layers if rng.random() < 0.7] or [l.name for l in self.layers[:1]]
            self.views.append({"name": name, "active": False, "main": i == 0, "crs": self.map_crs,
                               "scale": rng.choice([50000, 250000, 1000000, 4000000, 20000000]),
                               "theme": None, "visible_layers": visible})
        if self.views:
            rng.choice(self.views)["active"] = True
        self.designer = None  # (layout, elementos) si el chat está en el diseñador de un layout
        self.notes = []       # notas fijas del usuario («trabajo en EPSG:6372»)
        self.inegi = []       # claves de cartas de INEGI ya descargadas (como lo ve qgis_tools.project_context)
        self.inegi_latest = ""  # la que se bajó al último (línea «…; la más reciente: X»)
        self.smn = ""         # línea «Estaciones del SMN: …» (smn.context_line)
        self.sgm = ""         # línea «Cartas geológicas del SGM descargadas: …» (sgm.context_line)

    def vector(self, kind=None):
        layers = [l for l in self.layers if isinstance(l, Layer)]  # las tablas no cuentan como capas de mapa
        if kind:
            layers = [l for l in layers if l.kind == kind]
        return layers

    def layer(self, kind):
        found = self.vector(kind)
        return found[0] if found else None

    def raster(self):
        return next((l for l in self.layers if isinstance(l, RasterLayer)), None)

    def context(self):
        lines = ["SRC del mapa: %s" % self.map_crs]
        if len(self.views) > 1:
            lines.append("Lienzos (vistas de mapa): " + ", ".join(
                "'%s'%s (%d capas visibles)" % (v["name"], " [ACTIVO]" if v["active"] else "", len(v["visible_layers"]))
                for v in self.views))
        if self.active is not None:
            lines.append("Capa activa: %s [id=%s]" % (self.active.name, self.active.id))
        if not self.layers:
            lines.append("El proyecto no tiene capas.")
        lines += [l.describe() for l in self.layers]
        if self.layouts:
            lines.append("Layouts:\n" + "\n".join(l.describe() for l in self.layouts))
        else:
            lines.append("Layouts: ninguno")
        if self.inegi:
            from owen.core.inegi import context_line
            lines.append(context_line([{"code": c, "time": 2 if c == self.inegi_latest else 1} for c in self.inegi]))
        if self.smn:
            lines.append(self.smn)
        if self.sgm:
            lines.append(self.sgm)
        if self.designer:
            from owen.core.designer import designer_context
            lay, items = self.designer
            lines.append(designer_context(lay.name, lay.w, lay.h, items))
        for extra in getattr(self, "extra_context", None) or []:
            lines.append(extra)
        if self.notes:
            from owen.tools.notes_tools import format_notes
            lines.append(format_notes(self.notes))
        return "\n".join(lines)


def make_project(seed=None, **kw):
    return Project(random.Random(seed), **kw)
