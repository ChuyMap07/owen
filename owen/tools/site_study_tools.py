"""«¿Dónde conviene poner una clínica en Reynosa?»: junta los datos, ordena los sitios, revisa y guarda (v13).

Lo que faltaba del agente de proyecto: `open_site_planner` compara capas que la persona ya tiene; `site_study` consigue lo
que falta. Población por AGEB del Censo de INEGI, o cualquier capa de polígonos con un campo de población (otro país,
colonias propias); servicios y vías de OpenStreetMap, o capas del proyecto. Todo se calcula sobre copias en UTM.

Punto de recuperación: el Censo queda en su carpeta y cada consulta de OpenStreetMap se guarda en `fuentes/`, así que
repetir la petición sigue desde lo que ya se consiguió. Los reintentos tienen límite y quedan escritos en el LEEME.
"""
from dataclasses import dataclass, field
from datetime import datetime
import json
import math
import os
from pathlib import Path
import time

from ..core import site_study as S
from ..core.i18n import tr
from ..core.site_rank import Site, compare
from .registry import Param, RISK_EDIT, ToolError

MAX_SITES = 2000


@dataclass
class Data:
    """Todo en la misma proyección métrica: geometrías de QGIS, sin capas abiertas."""
    crs: object
    zones: list                       # [(id, geometría, población)]
    sites: list                       # [(id, QgsPointXY)]
    places: list                      # [(QgsPointXY, nombre)]
    roads: list                       # [geometría]
    blocked: list = field(default_factory=list)


def _root():
    from .source_tools import ask_download_dir
    root = ask_download_dir()
    if not root:
        raise ToolError("No descargué nada: falta elegir la carpeta de descargas.")
    return os.path.normpath(root)


def _kind(layer):
    kind = layer.geometryType()
    return int(getattr(kind, "value", kind))


def _layer(qtools, ref, kind, what):
    from qgis.core import QgsVectorLayer
    layer = qtools.resolve_layer(ref)
    if not isinstance(layer, QgsVectorLayer) or _kind(layer) not in kind:
        raise ToolError("La capa «%s» no sirve como %s: hace falta %s." % (
            layer.name(), tr(what), tr({0: "una capa de puntos", 1: "una capa de líneas", 2: "una capa de polígonos"}[kind[0]])))
    if not layer.crs().isValid():
        raise ToolError("La capa «%s» no tiene sistema de coordenadas. Asígnaselo y vuelve a pedirlo." % layer.name())
    return layer


def _features(layer):
    """La selección, si hay; si no, todo (respeta el filtro de la capa)."""
    return list(layer.getSelectedFeatures() if layer.selectedFeatureCount() else layer.getFeatures())


def _utm(extent, crs, project):
    from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform
    wgs = QgsCoordinateReferenceSystem("EPSG:4326")
    box = QgsCoordinateTransform(crs, wgs, project).transformBoundingBox(extent)
    c = box.center()
    if box.width() > 6 or not -80 <= c.y() <= 84:
        raise ToolError("La zona es demasiado grande para compararla con medidas en metros. Selecciona una ciudad o un municipio.")
    zone = min(60, int((c.x() + 180) // 6) + 1)
    return QgsCoordinateReferenceSystem("EPSG:%d" % ((32600 if c.y() >= 0 else 32700) + zone)), box


def _move(geom, transform):
    from qgis.core import QgsGeometry
    out = QgsGeometry(geom)
    out.transform(transform)
    return out if out.isGeosValid() else out.makeValid()


# ------------------------------------------------------------------ municipio y Censo
def _municipality(root, place, state, log):
    """Clave de cinco dígitos y nombre. Primero lo que ya hay en el equipo; si no, el índice municipal de la RMGIR."""
    from ..core import marco, riesgos_mx
    from .source_tools import _in_thread
    codes = [c for c in marco.states_in(state or "") if c != "00"]
    if state and str(state).strip().isdigit() and marco.state(state):
        codes = [str(state).strip().zfill(2)]
    if state and marco.plain(state) == "mexico":
        codes = ["15"]
    if state and len(codes) != 1:
        raise ToolError("No reconozco el estado «%s»." % state)
    names = {}
    table = os.path.join(root, "INEGI_Censo", "nacional", "municipios.csv")
    if os.path.exists(table):
        import csv
        with open(table, encoding="utf-8-sig", newline="") as fh:
            for rec in csv.DictReader(fh):
                key = str(rec.get("CVEGEO") or rec.get("CVE") or "").zfill(5)
                if len(key) == 5 and key.isdigit():
                    names[key] = rec.get("NOMBRE") or rec.get("NOM_MUN") or ""
    if not any(names.values()):
        params = dict(where="CVE_ENT='%s'" % codes[0] if codes else "1=1", f="json",
                      outFields="OBJECTID,CVE_ENT,CVE_MUN,NOM_MUN", returnGeometry="false")
        try:
            names = _in_thread(lambda: {k: a["NOM_MUN"] for k, a, _g in riesgos_mx.query("ciclones", params, riesgos_mx.read)})
        except (OSError, ValueError, KeyError) as exc:
            if str(place).strip().isdigit() and len(str(place).strip()) == 5:
                names = {str(place).strip(): str(place).strip()}
            elif codes:
                log.append("Índice de municipios sin respuesta (%s): busco el nombre en el Censo del estado." % exc)
                return codes[0], None
            else:
                raise ToolError("No pude consultar la lista de municipios. Dime también el estado, por ejemplo "
                                "«%s, Tamaulipas»." % place)
    if codes:
        names = {k: v for k, v in names.items() if k.startswith(codes[0])}
    try:
        code = S.find_municipality(place, names)
    except S.StudyError as exc:
        raise ToolError(str(exc)) from exc
    return code, names[code]


def _census(qtools, root, place, state, column, log):
    """(capa del Censo por AGEB, entidades del municipio, nombre del municipio)."""
    from qgis.core import QgsVectorLayer
    from ..core import marco
    code, name = _municipality(root, place, state, log)
    result = qtools.registry.execute("download_census", {"states": [code[:2]], "level": "ageb", "variables": [column], "load": False})
    layer = QgsVectorLayer(result["files"][0] + "|layername=censo_ageb", "censo", "ogr")
    if not layer.isValid() or layer.fields().indexOf(column) < 0:
        raise ToolError("El Censo no trae esa población por AGEB. Prueba con otro servicio.")
    rows = list(layer.getFeatures())
    if len(code) == 2:
        names = {f["CVEGEO"][:5]: f["NOMBRE"] for f in rows if f["NOMBRE"]}
        try:
            code = S.find_municipality(place, names)
        except S.StudyError as exc:
            raise ToolError(str(exc)) from exc
        name = names[code]
    rows = [f for f in rows if str(f["CVEGEO"]).startswith(code)]
    if not rows:
        raise ToolError("%s no tiene AGEB urbanas en el Censo: es un municipio rural. Usa tu propia capa de población." % name)
    log.append("Población: Censo de Población y Vivienda 2020 de INEGI, %d AGEB urbanas de %s (%s)." % (len(rows), name, code))
    short = (marco.state(code[:2]) or {"short": ""})["short"]
    return layer, rows, "%s, %s" % (name, short) if short else name


def _largest_town(rows, crs, project, log):
    """Ensenada u Othón P. Blanco miden cientos de km: se estudia la localidad con más AGEB y se dice."""
    from qgis.core import QgsRectangle
    box = QgsRectangle()
    for f in rows:
        box.combineExtentWith(f.geometry().boundingBox())
    if _utm_span(box, crs, project) <= S.MAX_SPAN:
        return rows
    towns = {}
    for f in rows:
        towns.setdefault(str(f["CVEGEO"])[:9], []).append(f)
    key, best = max(towns.items(), key=lambda kv: len(kv[1]))
    log.append("El municipio es muy extenso: estudié sólo su localidad más grande (clave %s, %d de %d AGEB)." % (key, len(best), len(rows)))
    return best


def _utm_span(box, crs, project):
    from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform
    b = QgsCoordinateTransform(crs, QgsCoordinateReferenceSystem("EPSG:4326"), project).transformBoundingBox(box)
    return max(b.width(), b.height())


# ------------------------------------------------------------------ OpenStreetMap con punto de recuperación
def _osm(cache, name, query, parse, log, get=None, sleep=None, tries=S.TRIES):
    """Resultado de una consulta: del archivo guardado si es reciente; si no, hasta cuatro intentos entre dos servidores. None si no se pudo."""
    from . import background, geocode_tools
    from .source_tools import _in_thread
    import hashlib
    from urllib.parse import urlencode
    get, sleep = get or geocode_tools._get, sleep or time.sleep
    path = Path(cache) / ("%s_%s.json" % (name, hashlib.sha256(query.encode()).hexdigest()[:12]))
    old = None
    if path.exists():
        try:
            old = (parse(path.read_text(encoding="utf-8")), datetime.fromtimestamp(path.stat().st_mtime))
        except (OSError, ValueError, KeyError):
            old = None
        if old and (datetime.now() - old[1]).days < S.CACHE_DAYS:
            log.append("%s: OpenStreetMap, consulta guardada del %s." % (name, old[1].strftime("%Y-%m-%d")))
            return old[0]
    for i in range(tries):
        if background.cancel_requested():
            raise ToolError("Detuve el estudio. Lo que ya se bajó se queda guardado.")
        try:
            server = S.OVERPASS[i % len(S.OVERPASS)]
            raw = _in_thread(lambda: get(server, urlencode({"data": query}), timeout=100))
            found = parse(raw)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(raw, encoding="utf-8")
            log.append("%s: OpenStreetMap, %d elementos, consultado el %s." % (name, len(found), datetime.now().strftime("%Y-%m-%d %H:%M")))
            return found
        except (OSError, ValueError, KeyError) as exc:
            log.append("%s: intento %d de %d sin respuesta (%s)." % (name, i + 1, tries, str(exc)[:120]))
            if i + 1 < tries:
                _in_thread(lambda i=i: sleep(S.WAIT[i]))
    if old:
        log.append("%s: usé la consulta guardada del %s." % (name, old[1].strftime("%Y-%m-%d")))
        return old[0]
    return None


# ------------------------------------------------------------------ cálculo (en otro hilo: sólo geometrías)
def _index(geoms):
    from qgis.core import QgsFeature, QgsSpatialIndex
    index = QgsSpatialIndex()
    for i, g in enumerate(geoms):
        f = QgsFeature()
        f.setId(i)
        f.setGeometry(g)
        index.addFeature(f)
    return index


def _nearest(index, geoms, point, g):
    """Distancia al elemento más cercano. El índice compara rectángulos: se miden varios candidatos."""
    best = math.inf
    for k in (8, 64):
        ids = index.nearestNeighbor(point, k)
        best = min((g.distance(geoms[i]) for i in ids), default=math.inf)
        # ningún elemento cuyo rectángulo quede más lejos que `best` puede ganar
        from qgis.core import QgsRectangle
        if best == math.inf or len(ids) < k:
            break
        near = index.intersects(QgsRectangle(point.x() - best, point.y() - best, point.x() + best, point.y() + best))
        if len(near) <= k:
            return min([best] + [g.distance(geoms[i]) for i in near])
    return best


def calculate(data, radius, weights, count, step=10):
    """(sitios con distancias, ordenados), pesos efectivos, escenarios, rangos y recomendados."""
    from qgis.core import QgsGeometry
    zones = [z[1] for z in data.zones]
    area = [g.area() for g in zones]
    zi = _index(zones)
    pi = _index([QgsGeometry.fromPointXY(p) for p, _n in data.places])
    pg = [QgsGeometry.fromPointXY(p) for p, _n in data.places]
    ri = _index(data.roads)
    bi = _index(data.blocked)
    sites = []
    for fid, point in data.sites:
        g = QgsGeometry.fromPointXY(point)
        reach = g.buffer(radius, 12)
        people = 0.0
        for i in zi.intersects(reach.boundingBox()):
            if area[i] > 0:
                people += data.zones[i][2] * min(1.0, reach.intersection(zones[i]).area() / area[i])
        service = _nearest(pi, pg, point, g) if pg else 0.0
        road = _nearest(ri, data.roads, point, g) if data.roads else 0.0
        out = any(data.blocked[i].intersects(g) for i in bi.intersects(g.boundingBox()))
        sites.append(Site(fid, (point.x(), point.y()), round(people, 1), round(service, 1), round(road, 1), out))
    try:
        rows, used, cases, ranges = compare(sites, list(weights), step)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    return rows, used, cases, ranges, S.spread(rows, count, 2 * radius)


def verify(data, result, radius):
    """Revisión antes de entregar: recalcula por otro camino lo que se va a recomendar. Devuelve los problemas."""
    from qgis.core import QgsGeometry
    rows, _used, _cases, _ranges, best = result
    problems = []
    if len(rows) != len(data.sites):
        problems.append("Faltan sitios en el resultado.")
    total = sum(z[2] for z in data.zones)
    for s in best:
        from qgis.core import QgsPointXY
        g = QgsGeometry.fromPointXY(QgsPointXY(*s.xy))
        direct = min((math.hypot(p.x() - s.xy[0], p.y() - s.xy[1]) for p, _n in data.places), default=0.0)
        if abs(direct - s.service) > 1:
            problems.append("La distancia al servicio del sitio %d no coincide al medirla de nuevo." % s.fid)
        if data.roads and abs(min(g.distance(r) for r in data.roads) - s.road) > 1:
            problems.append("La distancia a la vía del sitio %d no coincide al medirla de nuevo." % s.fid)
        if s.demand > total * 1.001:
            problems.append("La población cercana al sitio %d supera a la de toda la zona." % s.fid)
        if any(b.intersects(g) for b in data.blocked):
            problems.append("El sitio %d cae en una zona excluida." % s.fid)
    return problems


# ------------------------------------------------------------------ salida
def _table(path, name, geom, crs, fields, rows, first):
    from qgis.core import QgsFeature, QgsField, QgsFields, QgsProject, QgsVectorFileWriter, QgsWkbTypes
    from .data_tools import _variant
    schema = QgsFields()
    for key, kind in fields:
        schema.append(QgsField(key, _variant(kind)))
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName, opts.layerName, opts.fileEncoding = "GPKG", name, "UTF-8"
    actions = getattr(QgsVectorFileWriter, "ActionOnExistingFile", QgsVectorFileWriter)
    opts.actionOnExistingFile = actions.CreateOrOverwriteFile if first else actions.CreateOrOverwriteLayer
    kind = {"Point": QgsWkbTypes.Point, "MultiPolygon": QgsWkbTypes.MultiPolygon,
            "MultiLineString": QgsWkbTypes.MultiLineString}[geom]
    writer = QgsVectorFileWriter.create(str(path), schema, kind, crs, QgsProject.instance().transformContext(), opts)
    if writer.hasError():
        raise ToolError("No pude guardar el estudio en «%s»." % path)
    for g, values in rows:
        if geom != "Point":
            g.convertToMultiType()
        f = QgsFeature(schema)
        f.setGeometry(g)
        f.setAttributes(list(values))
        writer.addFeature(f)
    del writer


def _open(path, name, title):
    from qgis.core import QgsVectorLayer
    layer = QgsVectorLayer("%s|layername=%s" % (path, name), title, "ogr")
    if not layer.isValid():
        raise ToolError("No pude abrir la capa «%s» del estudio." % title)
    return layer


def _alias(layer, names):
    for key, label in names.items():
        i = layer.fields().indexOf(key)
        if i >= 0:
            layer.setFieldAlias(i, tr(label))


COLORS = ("#f3f1e8", "#d5e6cf", "#9ccfae", "#4ea98f", "#176d6d")


def _style_zones(layer, scores):
    from qgis.core import QgsFillSymbol, QgsGraduatedSymbolRenderer, QgsMarkerSymbol, QgsRendererRange
    ordered = sorted(scores)
    cuts = sorted({round(ordered[min(len(ordered) - 1, int(len(ordered) * q))], 1) for q in (0, .2, .4, .6, .8, 1)})
    cuts[0], cuts[-1] = math.floor(ordered[0]), math.ceil(ordered[-1])
    if len(cuts) < 2 or cuts[0] == cuts[-1]:
        cuts = [cuts[0], cuts[0] + 1]
    colors = COLORS[-(len(cuts) - 1):]
    ranges = []
    for low, high, color in zip(cuts, cuts[1:], colors):
        if _kind(layer) == 0:
            symbol = QgsMarkerSymbol.createSimple({"name": "circle", "size": "3.4", "color": color, "outline_color": "#33544f",
                                                   "outline_width": "0.2"})
        else:
            symbol = QgsFillSymbol.createSimple({"color": color, "outline_color": "#ffffff", "outline_width": "0.12"})
        ranges.append(QgsRendererRange(low, high, symbol, "%g – %g" % (low, high)))
    layer.setRenderer(QgsGraduatedSymbolRenderer("puntos", ranges))


def _style_best(layer):
    from qgis.core import (QgsMarkerSymbol, QgsPalLayerSettings, QgsSingleSymbolRenderer, QgsTextFormat,
                           QgsVectorLayerSimpleLabeling)
    from qgis.PyQt.QtGui import QColor, QFont
    layer.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
        {"name": "circle", "size": "7", "color": "#d1495b", "outline_color": "#ffffff", "outline_width": "0.6"})))
    fmt = QgsTextFormat()
    font = QFont()
    font.setBold(True)
    fmt.setFont(font)
    fmt.setSize(10)
    fmt.setColor(QColor("#ffffff"))
    settings = QgsPalLayerSettings()
    settings.fieldName = "lugar"
    settings.setFormat(fmt)
    try:
        from qgis.core import Qgis
        settings.placement = Qgis.LabelPlacement.OverPoint
    except AttributeError:
        settings.placement = QgsPalLayerSettings.OverPoint
    settings.displayAll = True
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)


def _style_simple(layer, kind):
    from qgis.core import QgsLineSymbol, QgsMarkerSymbol, QgsSingleSymbolRenderer
    symbol = (QgsMarkerSymbol.createSimple({"name": "cross_fill", "size": "2.6", "color": "#2b3a67", "outline_color": "#ffffff",
                                            "outline_width": "0.2"}) if kind == "places" else
              QgsLineSymbol.createSimple({"color": "#8d8a83", "width": "0.3"}))
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))


def _folder(root, service, place):
    base = Path(root) / S.FOLDER
    name = "%s_%s_%s" % (service, S.slug(place), datetime.now().strftime("%Y-%m-%d"))
    folder, k = base / name, 1
    while folder.exists():
        k += 1
        folder = base / ("%s_%d" % (name, k))
    folder.mkdir(parents=True)
    return folder


def _weights(qtools, given):
    """Los que se piden; si no, los que la persona guardó para este proyecto; si no, los de ejemplo."""
    from ..core import settings
    from ..core.memory import project_key
    if given:
        try:
            return S.weights_from(given), ""
        except S.StudyError as exc:
            raise ToolError(str(exc)) from exc
    key = project_key(qtools.project.fileName())
    saved = settings.get("site_weights/" + key, "") if key else ""
    try:
        vals = [int(v) for v in saved.split(",")]
        if len(vals) == 3 and min(vals) >= 0 and sum(vals) == 100:
            return vals, tr("Usé los pesos que guardaste para este proyecto.")
    except (ValueError, AttributeError):
        pass
    return list(S.WEIGHTS), ""


def register(qtools):
    @qtools.registry.tool(
        "site_study",
        "Estudia DÓNDE CONVIENE poner un servicio (clínica, escuela, guardería, parque, farmacia, bomberos…) en un municipio: "
        "consigue sola la población por AGEB (Censo), los servicios que ya existen y las vías (OpenStreetMap), ordena las "
        "zonas y recomienda las mejores. En otro país o con datos propios: population=capa de polígonos y field=su población.",
        [Param("service", "string", "qué se quiere poner: clinica, hospital, guarderia, preescolar, primaria, secundaria, preparatoria, "
                                    "universidad, escuela, biblioteca, farmacia, mercado, parque, deportivo, bomberos, policia, "
                                    "adultos_mayores, gasolinera, banco"),
         Param("place", "string", "municipio de México (nombre o clave de cinco dígitos)", required=False),
         Param("state", "string", "estado del municipio", required=False),
         Param("population", "string", "capa de polígonos con población, en vez del Censo", required=False),
         Param("field", "string", "campo de población de esa capa", required=False),
         Param("sites", "string", "capa de puntos con las alternativas a comparar (si no, todas las zonas)", required=False),
         Param("services", "string", "capa del proyecto con los servicios existentes, en vez de OpenStreetMap", required=False),
         Param("roads", "string", "capa de vías del proyecto, en vez de OpenStreetMap", required=False),
         Param("exclude", "string", "capa de polígonos que se deben evitar", required=False),
         Param("weights", "array", "pesos de población, lejanía del servicio y cercanía a una vía, p. ej. [40,35,25]", required=False),
         Param("radius_m", "number", "radio de atención en metros", required=False, default=1000),
         Param("count", "integer", "cuántas zonas recomendar", required=False, default=5)],
        risk=RISK_EDIT, aliases={"servicio": "service", "municipio": "place", "municipality": "place", "estado": "state",
                                 "poblacion": "population", "radio": "radius_m", "pesos": "weights", "evitar": "exclude",
                                 "sitios": "sites", "vias": "roads", "layer": "population"})
    def site_study(service, place=None, state=None, population=None, field=None, sites=None, services=None, roads=None,
                   exclude=None, weights=None, radius_m=1000, count=5):
        from qgis.core import (NULL, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsPointXY,
                               QgsRectangle)
        from . import background
        from .source_tools import _in_thread
        asked = {k: v for k, v in dict(service=service, place=place, state=state, population=population, field=field, sites=sites,
                                       services=services, roads=roads, exclude=exclude, weights=weights, radius_m=radius_m,
                                       count=count).items() if v is not None}
        try:
            key = S.service_key(service)
        except S.StudyError as exc:
            raise ToolError(str(exc)) from exc
        if not 100 <= radius_m <= 20000 or not 1 <= count <= 20:
            raise ToolError("Usa un radio de 100 m a 20 km y de 1 a 20 zonas recomendadas.")
        if not population and not place:
            raise ToolError("¿En qué municipio? Por ejemplo «una clínica en Reynosa, Tamaulipas». También puedes usar tu propia "
                            "capa de población.")
        label, plural, tags, column, who, _rx = S.SERVICES[key]
        wanted, remembered = _weights(qtools, weights)
        project = qtools.project
        log, notes = [], []
        # Las capas del proyecto se revisan antes de bajar nada: un nombre equivocado no debe costar una descarga.
        own_pop = _layer(qtools, population, (2,), "población") if population else None
        own_sites = _layer(qtools, sites, (0,), "alternativas") if sites else None
        own_services = _layer(qtools, services, (0, 2), "servicios existentes") if services else None
        own_roads = _layer(qtools, roads, (1,), "vías") if roads else None
        avoid = _layer(qtools, exclude, (2,), "zonas que se evitan") if exclude else None
        root = _root()
        if own_pop is not None:
            names = [f.name() for f in own_pop.fields() if f.isNumeric()]
            if field not in names:
                raise ToolError("Dime qué campo de «%s» tiene la población. Campos con números: %s." % (
                    own_pop.name(), ", ".join(names[:15]) or "—"))
            rows, crs, column = _features(own_pop), own_pop.crs(), field
            title, who = place or own_pop.name(), "«%s»" % field
            log.append("Población: capa «%s», campo %s, %d polígonos%s." % (
                own_pop.name(), field, len(rows), " seleccionados" if own_pop.selectedFeatureCount() else ""))
        else:
            background._notify(2, tr("Consigo la población del Censo…"))
            layer, rows, title = _census(qtools, root, place, state, column, log)
            crs = layer.crs()
            rows = _largest_town(rows, crs, project, log)
        rows = [f for f in rows if f.hasGeometry() and not f.geometry().isEmpty()]
        if len(rows) < 2:
            raise ToolError("Hacen falta al menos dos polígonos con población para comparar.")
        if own_sites is None and len(rows) > MAX_SITES:
            raise ToolError("Son %d zonas; el límite es %d. Selecciona una parte de la capa y vuelve a pedirlo." % (len(rows), MAX_SITES))
        box = QgsRectangle()
        for f in rows:
            box.combineExtentWith(f.geometry().boundingBox())
        utm, wide = _utm(box, crs, project)
        to_utm = QgsCoordinateTransform(crs, utm, project)
        zones, empty = [], 0
        for f in rows:
            value = f[column]
            if value is None or value == NULL:
                value, empty = 0.0, empty + 1
            if float(value) < 0 or not math.isfinite(float(value)):
                raise ToolError("El campo «%s» tiene valores negativos: no es una población." % column)
            zones.append((f.id(), _move(f.geometry(), to_utm), float(value)))
        if not sum(z[2] for z in zones):
            raise ToolError("El campo «%s» está vacío en esta zona." % column)
        if empty:
            log.append("%d polígonos sin dato de población (confidencial o sin habitantes): cuentan como cero." % empty)
        if own_sites is not None:
            tx = QgsCoordinateTransform(own_sites.crs(), utm, project)
            points = []
            for f in _features(own_sites):
                g = f.geometry()
                if g.isNull() or g.isEmpty():
                    continue
                points.append((f.id(), QgsPointXY(_move(g, tx).centroid().asPoint())))
            if not 2 <= len(points) <= MAX_SITES:
                raise ToolError("Hacen falta de 2 a %d alternativas en «%s»." % (MAX_SITES, own_sites.name()))
            log.append("Alternativas: capa «%s», %d puntos." % (own_sites.name(), len(points)))
        else:
            points = [(fid, QgsPointXY(g.pointOnSurface().asPoint())) for fid, g, value in zones if value > 0]
        # Un margen de 5 km: el hospital más cercano puede estar del otro lado del límite municipal.
        k = 5000 / 111320.0
        area = [wide.xMinimum() - k, wide.yMinimum() - k, wide.xMaximum() + k, wide.yMaximum() + k]
        cache = Path(root) / S.FOLDER / "fuentes"
        from_wgs = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), utm, project)
        if own_services is not None:
            tx = QgsCoordinateTransform(own_services.crs(), utm, project)
            has = own_services.fields().indexOf("nombre") >= 0
            places = [(QgsPointXY(_move(f.geometry(), tx).centroid().asPoint()), str(f["nombre"]) if has else "")
                      for f in _features(own_services) if f.hasGeometry() and not f.geometry().isEmpty()]
            log.append("Servicios existentes: capa «%s», %d elementos." % (own_services.name(), len(places)))
        else:
            background._notify(60, tr("Busco en OpenStreetMap los servicios que ya existen…"))
            got = _osm(cache, "servicios_" + key, S.overpass_query(area, tags), S.parse_places, log)
            if got is None:
                raise ToolError("OpenStreetMap no respondió después de %d intentos, y sin los servicios que ya existen no puedo decir "
                                "dónde faltan. La población ya quedó guardada: escribe «reintenta» en unos minutos, o usa una capa "
                                "tuya: «con los servicios de la capa …»." % S.TRIES)
            places = [(from_wgs.transform(lon, lat), name) for lon, lat, name in got]
        if not places and own_services is not None:
            notes.append(tr("La capa «%s» no tiene servicios: la lejanía al servicio no contó.") % own_services.name())
        elif not places:
            notes.append(tr("OpenStreetMap no tiene %s registrados ahí. No significa que no existan: la lejanía al servicio no contó.")
                         % tr(plural))
        if own_roads is not None:
            tx = QgsCoordinateTransform(own_roads.crs(), utm, project)
            lines = [_move(f.geometry(), tx) for f in _features(own_roads) if f.hasGeometry() and not f.geometry().isEmpty()]
            log.append("Vías: capa «%s», %d líneas." % (own_roads.name(), len(lines)))
        elif wanted[2]:
            background._notify(72, tr("Busco en OpenStreetMap las vías principales…"))
            got = _osm(cache, "vias", S.overpass_query(area), S.parse_roads, log)
            if got is None:
                notes.append(tr("OpenStreetMap no respondió con las vías: la cercanía a una vía no contó esta vez."))
            lines = [QgsGeometry.fromPolylineXY([from_wgs.transform(x, y) for x, y in pts]) for pts, _n, _c in got or []]
        else:
            lines = []
        blocked = []
        if avoid is not None:
            tx = QgsCoordinateTransform(avoid.crs(), utm, project)
            blocked = [_move(f.geometry(), tx) for f in _features(avoid) if f.hasGeometry() and not f.geometry().isEmpty()]
            log.append("Zonas que se evitan: capa «%s», %d polígonos." % (avoid.name(), len(blocked)))
        if background.cancel_requested():
            raise ToolError("Detuve el estudio. Lo que ya se bajó se queda guardado.")
        data = Data(utm, zones, points, places, lines, blocked)
        background._notify(85, tr("Comparo %d zonas y pruebo otros pesos…") % len(points))
        result = _in_thread(lambda: calculate(data, float(radius_m), wanted, int(count)))
        problems = _in_thread(lambda: verify(data, result, float(radius_m)))
        if problems:
            raise ToolError("No entrego el estudio porque no pasó mi revisión: %s" % " ".join(problems))
        ranked, used, cases, ranges, best = result
        folder = _folder(root, key, title)
        gpkg = folder / "estudio.gpkg"
        background._notify(94, tr("Guardo el estudio…"))
        by_id = {z[0]: z for z in zones}
        numbers = [("id_origen", "int"), ("orden", "int"), ("puntos", "double"), ("poblacion", "int"), ("servicio_m", "int"),
                   ("via_m", "int"), ("excluido", "int"), ("mejor", "int"), ("peor", "int")]

        def values(s):
            r = ranges.get(s.fid)
            return [s.fid, s.rank, None if s.score is None else round(s.score, 1), int(round(s.demand)),
                    int(round(s.service)) if places else None, int(round(s.road)) if lines else None, int(s.excluded),
                    r.best if r else None, r.worst if r else None]
        shape = "Point" if own_sites is not None else "MultiPolygon"
        _table(gpkg, "zonas", shape, utm, numbers,
               [(QgsGeometry.fromPointXY(QgsPointXY(*s.xy)) if shape == "Point" else QgsGeometry(by_id[s.fid][1]), values(s))
                for s in ranked], True)
        _table(gpkg, "recomendadas", "Point", utm, [("lugar", "int")] + numbers,
               [(QgsGeometry.fromPointXY(QgsPointXY(*s.xy)), [i] + values(s)) for i, s in enumerate(best, 1)], False)
        made = [("zonas", tr("Prioridad para %s · %s") % (tr(label), title))]
        if lines and own_roads is None:
            _table(gpkg, "vias", "MultiLineString", utm, [], [(QgsGeometry(g), []) for g in lines], False)
            made.append(("vias", tr("Vías principales (OpenStreetMap)")))
        if places and own_services is None:
            _table(gpkg, "servicios", "Point", utm, [("nombre", "string")],
                   [(QgsGeometry.fromPointXY(p), [name]) for p, name in places], False)
            made.append(("servicios", tr("Ya existen: %s (OpenStreetMap)") % tr(plural)))
        made.append(("recomendadas", tr("Zonas recomendadas para %s · %s") % (tr(label), title)))
        ids = []
        top = project.layerTreeRoot()
        for name, text in made:
            lyr = _open(gpkg, name, text)
            if name == "zonas":
                _style_zones(lyr, [s.score for s in ranked if s.score is not None])
            elif name == "recomendadas":
                _style_best(lyr)
            else:
                _style_simple(lyr, "places" if name == "servicios" else "roads")
            _alias(lyr, {"lugar": "Lugar", "orden": "Orden", "puntos": "Puntos (0 a 100)", "poblacion": "Personas dentro del radio",
                         "servicio_m": "Metros al servicio más cercano", "via_m": "Metros a una vía principal",
                         "mejor": "Mejor puesto al cambiar pesos", "peor": "Peor puesto al cambiar pesos"})
            project.addMapLayer(lyr, False)
            top.insertLayer(0, lyr)
            qtools.mark_result(lyr)
            ids.append(lyr.id())
        if qtools.iface is not None:              # si no, el resultado puede quedar fuera de lo que se está viendo
            zone_layer = project.mapLayer(ids[0])
            qtools._canvas_extent_for(zone_layer, zone_layer.extent())
        qtools._push_undo("estudio de sitios", lambda ids=tuple(ids): project.removeMapLayers([i for i in ids if project.mapLayer(i)]))
        message = _summary(key, title, best, cases, ranges, radius_m, wanted, used, places, lines, who, notes, remembered, own_pop, folder)
        _readme(folder, message, log, wanted, used, radius_m, len(points), own_services, own_roads)
        from ..core import route_norms
        route_norms.LAST.clear()        # «ahora evita la capa X» habla de lo último que se hizo
        S.LAST.clear()
        S.LAST.update(asked, weights=wanted)
        return {"message": message, "layers": [n for _k, n in made], "layer_id": ids[-1], "folder": str(folder), "count": len(best)}


def _summary(key, title, best, cases, ranges, radius, wanted, used, places, lines, who, notes, remembered, own_pop, folder):
    label, plural = S.SERVICES[key][:2]
    out = [tr("Mejores zonas para %s en %s:") % (tr(label), title)]
    for i, s in enumerate(best, 1):
        text = tr("%d. %s personas (%s) a menos de %s") % (i, S.number(s.demand), tr(who), S.distance(radius))
        if places:
            text += "; " + tr("el servicio más cercano está a %s") % S.distance(s.service)
        if lines:
            text += "; " + tr("vía principal a %s") % S.distance(s.road)
        out.append(text + ".")
    changed = sum(c.leaders != cases[0].leaders for c in cases[1:])
    if len(cases) > 1:
        out.append(tr("La zona 1 sigue en primer lugar aunque cambien los pesos (%d pruebas).") % (len(cases) - 1) if not changed else
                   tr("Ojo: el primer lugar cambia en %d de %d pruebas con otros pesos. Decide qué te importa más y dímelo.") % (
                       changed, len(cases) - 1))
    out.append(tr("Pesos: población %d %%, lejanía del servicio %d %%, cercanía a una vía %d %%.") % tuple(wanted) +
               (" " + remembered if remembered else ""))
    out += notes
    out.append(tr("Son distancias en línea recta y OpenStreetMap puede estar incompleto: úsalo para elegir qué lugares visitar, "
                  "no como decisión final."))
    out.append(tr("Guardé el estudio y su método en %s") % folder)
    return "\n".join(out)


def _readme(folder, message, log, wanted, used, radius, total, own_services, own_roads):
    names = {"demand": "población", "service": "lejanía del servicio", "road": "cercanía a una vía"}
    lines = [message, "", "CÓMO SE HIZO", "Fecha: %s" % datetime.now().strftime("%Y-%m-%d %H:%M"),
             "Se compararon %d lugares. Cada criterio se lleva a una escala de 0 a 1 entre el valor más bajo y el más alto, y se suman "
             "con sus pesos (0 a 100 puntos)." % total,
             "Población: personas dentro de %s, repartiendo cada polígono según la parte que cae dentro del círculo." % S.distance(radius),
             "Las zonas recomendadas quedan a %s o más entre sí, para que no atiendan a la misma gente." % S.distance(2 * radius),
             "Pesos que contaron: %s. Un criterio igual en todos los lugares no cuenta y su peso se reparte." % ", ".join(
                 "%s %g %%" % (names[k], v) for k, v in used.items()),
             "Se repitió el cálculo pasando 10 puntos de un criterio a otro para ver si cambia el resultado.",
             "", "DATOS Y BITÁCORA"] + ["- " + l for l in log]
    if own_services is None or own_roads is None:
        lines += ["", "© Colaboradores de OpenStreetMap, licencia ODbL: https://www.openstreetmap.org/copyright"]
    lines += ["", "NO INCLUYE: tiempos de viaje, capacidad de los servicios, uso de suelo permitido, precio del terreno ni pendiente."]
    (folder / "LEEME_Owen.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (folder / "pesos.json").write_text(json.dumps({"pesos": wanted, "efectivos": used, "radio_m": radius}, ensure_ascii=False), encoding="utf-8")
