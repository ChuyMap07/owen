"""Una zona escrita como la diría una persona → polígono WGS84.

Acepta: la vista del mapa, una capa (o su selección), un rectángulo, unas coordenadas con radio, una carta de INEGI, un estado
de México, un país o cualquier lugar por su nombre (contorno de OpenStreetMap)."""
import json
import re
from urllib.parse import urlencode

from ..core.i18n import tr
from ..core.text import normalize
from .registry import ToolError

HELP = ("la vista del mapa, una capa, una carta, un estado, un país, una ciudad o municipio, un rectángulo «oeste,sur,este,norte» "
        "o «latitud, longitud, 5 km»")
VIEW = re.compile(r"^(?:(?:en |de |del |la |el |esta |este |mi |the |current |a |this )*(?:vista|canvas|mapa|zona|aqui|pantalla|view|"
                  r"map|area|here|tela|vue|carte|ecran|ici)(?: actual| del mapa| visible| de trabajo| do mapa| de la carte| extent)*)$")
_NUM = r"-?\d+(?:\.\d+)?"
_BOX = re.compile(r"^\s*\[?\s*(%s)\s*,\s*(%s)\s*,\s*(%s)\s*,\s*(%s)\s*\]?\s*$" % ((_NUM,) * 4))
_POINT = re.compile(r"^\s*(%s)\s*,\s*(%s)\s*[,;]?\s*(?:(?:radio|radius|a|rayon|raio)\s*(?:de\s*)?)?(\d+(?:\.\d+)?)\s*(km|m)\b\s*$"
                    % (_NUM, _NUM), re.I)
_AROUND = re.compile(r"^(?:a |en |within )?(\d+(?:\.\d+)?) ?(km|m) (?:de|del|alrededor de|around|of|from) (.+)$", re.I)
_PLACES = {}


class Zone:
    def __init__(self, name, geom, iso=None, note=""):
        self.name, self.geom, self.iso, self.note = name, geom, iso, note
        b = geom.boundingBox()
        self.box = (b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum())

    def wkt(self):
        return self.geom.asWkt(9)


def _wgs():
    from qgis.core import QgsCoordinateReferenceSystem
    return QgsCoordinateReferenceSystem("EPSG:4326")


def _to_wgs(geom, crs, project):
    from qgis.core import QgsCoordinateTransform
    geom.transform(QgsCoordinateTransform(crs, _wgs(), project))
    return geom


def _rect(w, s, e, n):
    from qgis.core import QgsGeometry, QgsRectangle
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise ToolError("Revisa el rectángulo: va en grados, en este orden: oeste, sur, este, norte.")
    return QgsGeometry.fromRect(QgsRectangle(w, s, e, n))


def circle(lat, lon, metres):
    """Círculo verdadero en metros alrededor de un punto (proyección centrada en él)."""
    from qgis.core import QgsCoordinateReferenceSystem, QgsGeometry, QgsPointXY, QgsProject
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ToolError("Escribe primero la latitud y después la longitud, por ejemplo «26.08, -98.28, 5 km».")
    if not 10 <= metres <= 500000:
        raise ToolError("El radio debe estar entre 10 m y 500 km.")
    crs = QgsCoordinateReferenceSystem.fromProj("+proj=aeqd +lat_0=%.8f +lon_0=%.8f +datum=WGS84 +units=m" % (lat, lon))
    return _to_wgs(QgsGeometry.fromPointXY(QgsPointXY(0, 0)).buffer(metres, 48), crs, QgsProject.instance())


def _countries():
    import os
    from qgis.core import QgsApplication, QgsVectorLayer
    lyr = QgsVectorLayer(os.path.join(QgsApplication.pkgDataPath(), "resources", "data", "world_map.gpkg")
                         + "|layername=countries", "paises", "ogr")
    return lyr if lyr.isValid() else None


def _iso(feature):
    names = feature.fields().names()
    for key in ("iso_a2", "ISO_A2", "iso_a2_eh", "ISO_A2_EH"):
        if key in names and re.fullmatch(r"[A-Z]{2}", str(feature[key] or "")):
            return str(feature[key])
    return None


def country_at(geom):
    """ISO de dos letras del país donde cae el centro de la zona, o None."""
    lyr = _countries()
    if lyr is None:
        return None
    from qgis.core import QgsFeatureRequest
    point = geom.pointOnSurface()
    for f in lyr.getFeatures(QgsFeatureRequest().setFilterRect(point.boundingBox().buffered(0.01))):
        if f.geometry().contains(point):
            return _iso(f)
    return None


def _country(text):
    """(nombre, geometría, iso) si el texto es exactamente un país, en cualquier idioma de Natural Earth."""
    from qgis.PyQt.QtCore import QLocale
    lyr = _countries()
    if lyr is None:
        return None
    n = re.sub(r"^(?:el |la |los |las |the |o |a |le )", "", normalize(text))
    keys = [k for k in lyr.fields().names() if re.fullmatch(r"name(?:_\w+)?|iso_a[23]|admin|sovereignt", k, re.I)]
    aliases = {"brasil": "BR", "estados unidos": "US", "eeuu": "US", "belice": "BZ", "panama": "PA", "peru": "PE", "mexico": "MX",
               "republica dominicana": "DO", "canada": "CA", "espana": "ES", "haiti": "HT", "etats unis": "US", "bresil": "BR",
               "mexique": "MX", "colombie": "CO", "perou": "PE", "chili": "CL", "argentine": "AR"}
    for f in lyr.getFeatures():
        iso = _iso(f)
        same = aliases.get(n) == iso if n in aliases else any(normalize(str(f[k] or "")) == n for k in keys)
        if not same and iso and n not in aliases:
            try:                                # nombre del país en español, inglés, portugués o francés según Qt
                same = n in _qt_names(iso, QLocale)
            except (AttributeError, TypeError):
                same = False
        if same:
            return re.sub(r"(?i)^(?:el|la|los|las|the|le) ", "", text.strip()).strip().capitalize() if text.islower() else text.strip(), \
                f.geometry(), iso
    return None


def _qt_names(iso, locale):
    loc = locale("und_" + iso)
    return {normalize(loc.nativeCountryName())} if hasattr(loc, "nativeCountryName") else set()


def _mx_state(text):
    from ..core import marco
    n = marco.plain(re.sub(r"(?i)^(?:el )?estado de (?!m[eé]xico\b)", "", text.strip()))
    if n in ("mexico", "00"):
        return None
    for cve, name, short, words in marco.STATES:
        if n in [marco.plain(name)] * (cve != "15") + [marco.plain(short)] + words:
            return short
    return None


def _place(text, metres=None):
    """Contorno de un lugar con el buscador de OpenStreetMap; si sólo hay un punto, 5 km alrededor. Con `metres`, un círculo."""
    from qgis.core import QgsGeometry
    from osgeo import ogr
    from . import geocode_tools
    text = re.sub(r"(?i)^(?:la|el|los|las|the)\s+(?!paz\b|habana\b|plata\b|union\b|salto\b|calera\b|cabos\b|mochis\b|palmas\b|angeles\b|"
                  r"vegas\b|victoria\b|carmen\b|alto\b)", "", text)
    key = normalize(text)
    if key not in _PLACES:
        try:
            raw = geocode_tools._get("%s/search?%s" % (geocode_tools.NOMINATIM, urlencode(
                {"q": text, "format": "jsonv2", "limit": 5, "polygon_geojson": 1, "polygon_threshold": 0.0002, "addressdetails": 1})))
            _PLACES[key] = json.loads(raw or "[]")
        except (OSError, ValueError) as exc:
            raise ToolError("No pude buscar «%s» en OpenStreetMap: %s" % (text, exc))
    rows = _PLACES[key]
    if not rows:
        _PLACES.pop(key)
        raise ToolError("No encontré «%s». Escribe también el estado o el país, o usa %s." % (text, HELP))
    row = next((r for r in rows if (r.get("geojson") or {}).get("type") in ("Polygon", "MultiPolygon")), rows[0])
    iso = str((row.get("address") or {}).get("country_code") or "").upper() or None
    name = row.get("name") or str(row.get("display_name", text)).split(",")[0]
    if metres:
        return Zone(tr("%s alrededor de %s") % ("%g km" % (metres / 1000), name), circle(float(row["lat"]), float(row["lon"]), metres), iso,
                    tr("Medí desde el centro de: %s.") % row.get("display_name", name))
    shape = row.get("geojson") or {}
    if shape.get("type") in ("Polygon", "MultiPolygon"):
        g = QgsGeometry()
        g.fromWkb(bytes(ogr.CreateGeometryFromJson(json.dumps(shape)).ExportToWkb()))
        return Zone(name, g.makeValid() if not g.isGeosValid() else g, iso, tr("Usé el contorno de: %s.") % row.get("display_name", name))
    return Zone(name, circle(float(row["lat"]), float(row["lon"]), 5000), iso,
                tr("No hay un contorno de «%s»; usé 5 km alrededor de su centro.") % row.get("display_name", name))


def _layer(qtools, text):
    from qgis.core import QgsMapLayer
    project = qtools.project if getattr(qtools, "project", None) else None
    if project is None:
        from qgis.core import QgsProject
        project = QgsProject.instance()
    lyr = project.mapLayer(text)
    if isinstance(lyr, QgsMapLayer):
        return lyr
    from .qgis_tools import own_layers
    hits = [x for x in own_layers() if normalize(x.name()) == normalize(text)]
    if len(hits) > 1:
        raise ToolError("Hay %d capas que se llaman «%s». Cambia el nombre de una y vuelve a pedirlo." % (len(hits), text))
    return hits[0] if hits else None


def _from_layer(lyr):
    from qgis.core import QgsGeometry, QgsProject, QgsVectorLayer
    if not lyr.crs().isValid():
        raise ToolError("«%s» no tiene sistema de referencia. Asígnalo antes de usarla como zona." % lyr.name())
    if not isinstance(lyr, QgsVectorLayer):
        return _to_wgs(QgsGeometry.fromRect(lyr.extent()), lyr.crs(), QgsProject.instance())
    rows = lyr.getSelectedFeatures() if lyr.selectedFeatureCount() else lyr.getFeatures()
    if int(getattr(lyr.geometryType(), "value", lyr.geometryType())) == 2:
        geom = QgsGeometry.unaryUnion([f.geometry() for f in rows if f.hasGeometry()])
    else:                                    # puntos o líneas: el rectángulo que los contiene
        geom = QgsGeometry.fromRect(lyr.boundingBoxOfSelected() if lyr.selectedFeatureCount() else lyr.extent())
    if geom.isEmpty() or not geom.area():
        raise ToolError("«%s» no tiene polígonos con superficie." % lyr.name())
    return _to_wgs(geom if geom.isGeosValid() else geom.makeValid(), lyr.crs(), QgsProject.instance())


def resolve(qtools, text):
    """→ Zone. Lanza ToolError con las formas que se aceptan."""
    from qgis.core import QgsCoordinateReferenceSystem, QgsGeometry, QgsProject
    text = str(text or "").strip().strip("«»\"'")
    if not text:
        raise ToolError("¿De qué zona? Puede ser %s." % HELP)
    n = normalize(text)
    m = _BOX.match(text)
    if m:
        geom = _rect(*map(float, m.groups()))
        return Zone(tr("rectángulo"), geom, country_at(geom))
    m = _POINT.match(text)
    if m:
        size = float(m[3]) * (1000 if m[4].lower() == "km" else 1)
        geom = circle(float(m[1]), float(m[2]), size)
        return Zone(tr("%s alrededor de %s") % ("%s %s" % (m[3], m[4].lower()), "%s, %s" % (m[1], m[2])), geom, country_at(geom))
    m = _AROUND.match(text)
    if m:
        return _place(m[3], float(m[1]) * (1000 if m[2].lower() == "km" else 1))
    lyr = _layer(qtools, text)
    if lyr is not None:
        geom = _from_layer(lyr)
        return Zone(lyr.name(), geom, country_at(geom))
    if VIEW.match(n):
        canvas = qtools.active_canvas() if hasattr(qtools, "active_canvas") else qtools.iface.mapCanvas()
        crs = canvas.mapSettings().destinationCrs()
        if not crs.isValid() or canvas.extent().isEmpty():
            raise ToolError("El mapa está vacío. Carga una capa o escribe el lugar.")
        geom = _to_wgs(QgsGeometry.fromRect(canvas.extent()), crs, QgsProject.instance())
        return Zone(tr("vista del mapa"), geom, country_at(geom))
    from ..core import inegi
    codes = inegi.codes_in(text)
    if codes:
        from ..core import cem
        box = cem.chart_bbox(codes[0]) if len(codes) == 1 else None
        if not box:
            raise ToolError("Escribe una sola carta 1:50 000 de INEGI, por ejemplo G14D83.")
        from qgis.core import QgsRectangle
        geom = _to_wgs(QgsGeometry.fromRect(QgsRectangle(*box)), QgsCoordinateReferenceSystem("EPSG:6372"), QgsProject.instance())
        return Zone(codes[0], geom, "MX")
    state = _mx_state(text)
    if state:
        from .global_raster_tools import _state_layer
        return Zone(state, _from_layer(_state_layer(qtools, state)), "MX")
    found = _country(text)
    if found:
        return Zone(*found)
    return _place(text)
