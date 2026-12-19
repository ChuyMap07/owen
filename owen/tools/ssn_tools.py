"""Fuente de datos: sismos del Servicio Sismológico Nacional (SSN, UNAM), bajados cuando se piden.

- download_ssn_quakes(kind, start, end, days, min_mag, max_mag, min_depth, max_depth, states, area, provider, file,
  load): recientes, sismos fuertes desde 1900 o el catálogo de un periodo (CSV del SSN ya bajado; si hacen falta
  sismos chicos, años viejos o provider=ssn, Owen abre el catálogo oficial en una ventana ya llenada y el usuario sólo
  resuelve el captcha (`ui/ssn_catalog.py`); si no, las localizaciones del SSN publicadas en EMSC; USGS si se pide). GPKG de puntos + CSV + LEEME en
  `<descargas>/SSN_Sismos/`, con estilo de magnitud y profundidad.
- make_quake_map(layer, kind, …): magnitud, profundidad, densidad, estado (coropletas con los contornos del Marco),
  tiempo (por año + controlador temporal), grafica (por año y Gutenberg-Richter) y perfil (profundidad vs distancia).
- quake_summary(layer): resumen con números y recomendaciones de qué hacer después.
- list_ssn_downloads.

La red y la escritura con OGR van en otro hilo (`_in_thread`): QGIS no se congela.
"""

import datetime as _dt
import json
import os
import time
import urllib.request

from .registry import Param, ToolError

PROP = "owen_ssn"          # propiedad de las capas de sismos (para encontrarlas sin nombre)
MAX_EVENTS = 250000


def _root():
    from .source_tools import ask_download_dir
    root = ask_download_dir()
    if not root:
        raise ToolError("No descargué nada: falta elegir la carpeta de descargas.")
    return os.path.normpath(root)


def _get(url, timeout=90, tries=4):
    from ..core import ssn
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ssn.UA})
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 - SSN, EMSC o USGS
                return resp.read()
        except OSError as exc:
            # FDSN responde 204 (sin contenido) cuando no hay sismos: no es un error
            if getattr(exc, "code", None) == 204:
                return b""
            last = exc
            if getattr(exc, "code", None) in (400, 404):
                break
            time.sleep(2 * (attempt + 1))
    raise ToolError("No pude consultar %s: %s" % (url.split("/")[2], last))


def _decode(raw):
    for enc in ("utf-8", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _as_float(v, what):
    if v is None or v == "":
        return None
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        raise ToolError("«%s» no es un número válido para %s." % (v, what))


def _date(v, end=False):
    from ..core import ssn
    if not v:
        return None
    s = str(v).strip()
    d = ssn._date_of(ssn.plain(s), end=end)
    if not d:
        found = ssn.period_in(ssn.plain(s))
        if found:
            return found[1] if end else found[0]
        raise ToolError("No entiendo la fecha «%s» (usa AAAA-MM-DD, «2017» o «septiembre de 2017»)." % v)
    return d


def _states(states):
    from ..core import marco
    if not states:
        return []
    if isinstance(states, str):
        states = [states]
    out = []
    for s in states:
        s = str(s).strip()
        if marco.plain(s) in ("mexico", "todo el pais", "todos", "todas", "nacional", "pais", "republica", "00"):
            return []
        up = s.upper().replace(".", "")
        from ..core import ssn
        if up in ssn.ABBR:
            out.append(ssn.ABBR[up])
            continue
        if s.isdigit() and marco.state(s):
            out.append(s.zfill(2))
            continue
        found = [c for c in marco.states_in(s) if c != "00"]
        if not found:
            raise ToolError("No reconozco el estado «%s»." % s)
        out += found
    return sorted(set(out))


def write_gpkg(recs, out, layer="sismos"):
    """Puntos (EPSG:4326) con los campos de ssn.FIELDS. Va en otro hilo."""
    from osgeo import ogr, osr
    from ..core import ssn
    if os.path.exists(out):
        os.remove(out)
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(out)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4326)
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    lyr = ds.CreateLayer(layer, srs, ogr.wkbPoint, ["SPATIAL_INDEX=YES"])
    types = {"anio": ogr.OFTInteger, "mes": ogr.OFTInteger, "latitud": ogr.OFTReal, "longitud": ogr.OFTReal,
             "profundidad": ogr.OFTReal, "magnitud": ogr.OFTReal}
    for f in ssn.FIELDS:
        fd = ogr.FieldDefn(f, types.get(f, ogr.OFTString))
        if f == "fecha_utc":
            fd = ogr.FieldDefn(f, ogr.OFTDateTime)
        elif f == "fecha":
            fd = ogr.FieldDefn(f, ogr.OFTDate)
        lyr.CreateField(fd)
    defn = lyr.GetLayerDefn()
    ds.StartTransaction()
    for r in recs:
        feat = ogr.Feature(defn)
        for f in ssn.FIELDS:
            v = r.get(f)
            if v is None or v == "":
                continue
            if f == "fecha_utc":
                feat.SetField(f, str(v).replace("T", " "))
            else:
                feat.SetField(f, v)
        g = ogr.Geometry(ogr.wkbPoint)
        g.AddPoint_2D(r["longitud"], r["latitud"])
        feat.SetGeometry(g)
        lyr.CreateFeature(feat)
    ds.CommitTransaction()
    ds = None


def states_source(root):
    """(ruta, capa, campo de clave) de contornos estatales ya descargados (Censo nacional o Marco), o None."""
    try:
        from ..core import poblacion_data as D
        p = D.paths(root)["contornos"]
        if os.path.exists(p):
            return p, "estados", "CVEGEO"
    except Exception:  # noqa: BLE001
        pass
    from ..core import marco
    for d in marco.downloaded(root):
        if d["cve"] == "00":
            f = marco.layer_file(d["folder"], "00", "estados")
            if f:
                return f, None, "CVE_ENT"
    return None


def assign_states(recs, source, only_missing=True, max_km=250):
    """Pone el estado a los sismos sin referencia del SSN: el contorno que lo contiene o el más cercano (mar) hasta
    max_km. Va en otro hilo (sólo OGR)."""
    from osgeo import ogr, osr
    from ..core import marco, ssn
    path, layer, key = source
    ds = ogr.Open(path)
    lyr = ds.GetLayerByName(layer) if layer else ds.GetLayer(0)
    src = lyr.GetSpatialRef()
    if src is None:
        src = osr.SpatialReference()
        src.ImportFromEPSG(6372)
    ll = osr.SpatialReference()
    ll.ImportFromEPSG(4326)
    ll.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    xf = osr.CoordinateTransformation(ll, src)
    polys = []
    for f in lyr:
        g = f.GetGeometryRef()
        if g is None:
            continue
        cve = str(f.GetField(key) or "")[:2].zfill(2)
        g = g.SimplifyPreserveTopology(300)
        polys.append((cve, g, g.GetEnvelope()))
    n = 0
    for r in recs:
        if only_missing and r["cve_ent"]:
            continue
        p = ogr.Geometry(ogr.wkbPoint)
        p.AddPoint_2D(r["longitud"], r["latitud"])
        p.Transform(xf)
        x, y = p.GetX(), p.GetY()
        best, bd = None, None
        for cve, g, (x0, x1, y0, y1) in polys:
            if x0 <= x <= x1 and y0 <= y <= y1 and g.Contains(p):
                best, bd = cve, 0
                break
        if best is None:
            for cve, g, (x0, x1, y0, y1) in polys:
                dx = max(x0 - x, 0, x - x1)
                dy = max(y0 - y, 0, y - y1)
                if dx > max_km * 1000 or dy > max_km * 1000:
                    continue
                d = g.Distance(p)
                if bd is None or d < bd:
                    best, bd = cve, d
            if bd is not None and bd > max_km * 1000:
                best = None
        if best:
            r["cve_ent"] = best
            r["estado"] = (marco.state(best) or {}).get("short", "")
            n += 1
    ds = None
    return n


def register(qtools):
    reg = qtools.registry

    # ------------------------------------------------------------------ estilos
    def _size_expr():
        # círculos que crecen con la energía (exponencial), de 1.2 mm (M2) a 14 mm (M8)
        return "scale_exp(coalesce(\"magnitud\", 2), 2, 8, 1.2, 14, 2.2)"

    def style_magnitude(lyr, sized=True):
        from qgis.core import (QgsCategorizedSymbolRenderer, QgsFeatureRequest, QgsMarkerSymbol, QgsProperty,
                               QgsRendererCategory, QgsSymbolLayer)
        from ..core import ssn
        cats = []
        for _lo, _hi, name, col in ssn.DEPTH_CLASSES:
            sym = QgsMarkerSymbol.createSimple({"name": "circle", "color": col + "d0", "outline_color": "60,60,60,200",
                                                "outline_width": "0.15", "size": "2.2"})
            if sized:
                sym.symbolLayer(0).setDataDefinedProperty(QgsSymbolLayer.Property.PropertySize if hasattr(
                    QgsSymbolLayer, "Property") else QgsSymbolLayer.PropertySize, QgsProperty.fromExpression(
                    _size_expr()))
            cats.append(QgsRendererCategory(name, sym, name))
        r = QgsCategorizedSymbolRenderer("clase_prof", cats)
        r.setOrderBy(QgsFeatureRequest.OrderBy([QgsFeatureRequest.OrderByClause("magnitud", False)]))
        r.setOrderByEnabled(True)
        lyr.setRenderer(r)
        lyr.triggerRepaint()

    def style_density(lyr):
        from qgis.core import QgsHeatmapRenderer, QgsStyle
        r = QgsHeatmapRenderer()
        r.setRadius(9)
        try:
            from qgis.core import Qgis
            r.setRadiusUnit(Qgis.RenderUnit.Millimeters)
        except Exception:  # noqa: BLE001
            pass
        ramp = QgsStyle.defaultStyle().colorRamp("Magma") or QgsStyle.defaultStyle().colorRamp("Reds")
        if ramp:
            r.setColorRamp(ramp)
        lyr.setRenderer(r)
        lyr.setOpacity(0.85)
        lyr.triggerRepaint()

    def style_years(lyr):
        from qgis.core import (QgsClassificationEqualInterval, QgsGraduatedSymbolRenderer, QgsMarkerSymbol,
                               QgsStyle)
        sym = QgsMarkerSymbol.createSimple({"name": "circle", "size": "2", "outline_width": "0.1",
                                            "outline_color": "50,50,50,150"})
        r = QgsGraduatedSymbolRenderer("anio")
        r.setSourceSymbol(sym)
        r.setClassificationMethod(QgsClassificationEqualInterval())
        r.updateClasses(lyr, 6)
        ramp = QgsStyle.defaultStyle().colorRamp("Viridis")
        if ramp:
            r.updateColorRamp(ramp)
        lyr.setRenderer(r)
        try:
            from qgis.core import Qgis, QgsVectorLayerTemporalProperties
            tp = lyr.temporalProperties()
            tp.setIsActive(True)
            tp.setMode(Qgis.VectorTemporalMode.FeatureDateTimeInstantFromField if hasattr(Qgis, "VectorTemporalMode")
                       else QgsVectorLayerTemporalProperties.ModeFeatureDateTimeInstantFromField)
            tp.setStartField("fecha_utc")
        except Exception:  # noqa: BLE001 - QGIS viejo: sin controlador temporal
            pass
        lyr.triggerRepaint()

    # ------------------------------------------------------------------ capas
    def _add(path, name, zoom=True):
        from qgis.core import QgsProject, QgsVectorLayer
        lyr = QgsVectorLayer(path + "|layername=sismos", name, "ogr")
        if not lyr.isValid():
            raise ToolError("No pude abrir %s." % path)
        lyr.setCustomProperty(PROP, "1")
        style_magnitude(lyr)
        proj = QgsProject.instance()
        proj.addMapLayer(lyr, False)
        proj.layerTreeRoot().insertLayer(0, lyr)
        lid = lyr.id()
        qtools._push_undo("capa '%s'" % name, lambda lid=lid: QgsProject.instance().removeMapLayer(lid))
        if zoom:
            try:
                _zoom(lyr)
            except Exception:  # noqa: BLE001 - el acercamiento es un extra
                pass
        return lyr

    def _zoom(lyr):
        from qgis.core import QgsCoordinateTransform, QgsProject
        from qgis.utils import iface
        if not iface or lyr.featureCount() == 0:
            return
        canvas = iface.mapCanvas()
        xf = QgsCoordinateTransform(lyr.crs(), canvas.mapSettings().destinationCrs(), QgsProject.instance())
        ext = xf.transformBoundingBox(lyr.extent())
        ext.scale(1.1)
        canvas.setExtent(ext)
        canvas.refresh()

    def _release(path):
        from qgis.core import QgsProject
        proj = QgsProject.instance()
        for lid, lyr in list(proj.mapLayers().items()):
            try:
                src = lyr.source().split("|")[0]
            except Exception:  # noqa: BLE001
                continue
            if os.path.normcase(os.path.abspath(src)) == os.path.normcase(os.path.abspath(path)):
                proj.removeMapLayer(lid)

    def _area(area):
        """(nombre, bbox lon/lat, geometría en EPSG:4326) de una capa de área."""
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsProject
        lyr = qtools.resolve_layer(area)
        if not hasattr(lyr, "selectedFeatureCount"):
            raise ToolError("«%s» no es una capa vectorial." % lyr.name())
        feats = lyr.selectedFeatures() if lyr.selectedFeatureCount() else list(lyr.getFeatures())
        xf = QgsCoordinateTransform(lyr.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance())
        geoms = []
        for f in feats:
            g = QgsGeometry(f.geometry())
            if g.isEmpty():
                continue
            g.transform(xf)
            geoms.append(g)
        if not geoms:
            raise ToolError("La capa «%s» no tiene geometrías." % lyr.name())
        g = QgsGeometry.unaryUnion(geoms)
        b = g.boundingBox()
        return lyr.name(), (b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum()), g

    def _local_folders(root):
        from ..core import ssn
        home = os.path.expanduser("~")
        return [os.path.join(root, ssn.FOLDER, ssn.CSV_FOLDER), os.path.join(root, ssn.FOLDER), root,
                os.path.join(home, "Downloads"), os.path.join(home, "Descargas")]

    def _fetch_fdsn(provider, start, end, bbox, mn, mx, dmin, dmax, notify_base=5, span=70, international=False):
        from . import background
        from .source_tools import _in_thread
        from ..core import ssn
        parts = ssn.chunks(start, end, ssn.chunk_days(start, end, mn))
        out = []
        for i, (a, b) in enumerate(parts):
            if background.cancel_requested():
                raise ToolError("Consulta de sismos cancelada.")
            background._notify(notify_base + span * i / max(1, len(parts)),
                               "Pido a %s los sismos del %s al %s…" % ("EMSC" if provider == "emsc" else "USGS", a, b))
            if provider == "usgs":
                url = ssn.usgs_url(a, b, bbox, mn, mx, dmin, dmax)
                txt = _decode(_in_thread(lambda: _get(url)))
                got = ssn.parse_usgs(txt, international=international)
                if len(got) >= 20000:
                    raise ToolError("El USGS alcanzó el límite de resultados. Acorta el periodo o sube la magnitud.")
            else:
                url = ssn.emsc_url(a, b, bbox, mn, mx, dmin, dmax)
                txt = _decode(_in_thread(lambda: _get(url)))
                got = ssn.parse_emsc(txt)
            out += got
            if len(out) > MAX_EVENTS:
                raise ToolError("Son más de %s sismos: pide un periodo más corto o una magnitud mínima más alta."
                                % "{:,}".format(MAX_EVENTS))
        return out

    def _strong(notify=True):
        from . import background
        from .source_tools import _in_thread
        from ..core import ssn
        if notify:
            background._notify(10, "Bajo la lista de sismos fuertes del SSN (desde 1900)…")
        return ssn.parse_strong(_decode(_in_thread(lambda: _get(ssn.STRONG_URL, timeout=120))))

    @reg.tool("download_ssn_quakes",
              "Descarga sismos de México o de otro país (country, USGS, UTC) y los carga como puntos "
              "(magnitud = tamaño, profundidad = color). kind: recientes (últimos días; days), fuertes (sismos fuertes "
              "desde 1900), catalogo (un periodo: start/end; con sismos chicos, años viejos o provider=ssn abre el "
              "catálogo oficial del SSN y el usuario sólo resuelve el captcha; si no, las localizaciones del SSN "
              "publicadas en EMSC; provider=usgs para el USGS). Filtros: min_mag, "
              "max_mag, min_depth, max_depth (km), states (estados) o area (capa). Guarda GPKG, CSV y LEEME en "
              "«SSN_Sismos».",
              [Param("kind", "string", "recientes, fuertes o catalogo", required=False, default="catalogo",
                     enum=["recientes", "fuertes", "catalogo"]),
               Param("start", "string", "fecha inicial (AAAA-MM-DD, «2017», «septiembre de 2017»)", required=False),
               Param("end", "string", "fecha final", required=False),
               Param("days", "integer", "últimos N días (recientes)", required=False),
               Param("min_mag", "number", "magnitud mínima", required=False),
               Param("max_mag", "number", "magnitud máxima", required=False),
               Param("min_depth", "number", "profundidad mínima en km", required=False),
               Param("max_depth", "number", "profundidad máxima en km", required=False),
               Param("states", "array", "estados por nombre, clave o abreviatura del SSN; vacío = todo México",
                     required=False),
               Param("area", "string", "capa del área (sus entidades seleccionadas o todas)", required=False),
               Param("country", "string", "país para el catálogo internacional del USGS", required=False),
               Param("provider", "string", "auto, ssn (catálogo oficial, con captcha), emsc usgs o csn (histórico de Chile)", required=False,
                     default="auto", enum=["auto", "ssn", "emsc", "usgs", "csn"]),
               Param("file", "string", "ruta de un CSV del catálogo del SSN", required=False),
               Param("load", "boolean", "cargarlos al mapa", required=False, default=True)],
              risk="read",
              aliases={"tipo": "kind", "type": "kind", "desde": "start", "inicio": "start", "from": "start",
                       "fecha_inicial": "start", "hasta": "end", "fin": "end", "to": "end", "fecha_final": "end",
                       "dias": "days", "magnitud_minima": "min_mag", "minmag": "min_mag", "magnitude": "min_mag",
                       "magnitud": "min_mag", "maxmag": "max_mag", "magnitud_maxima": "max_mag",
                       "profundidad_minima": "min_depth", "profundidad_maxima": "max_depth", "estado": "states",
                       "estados": "states", "state": "states", "entidad": "states", "capa": "area", "layer": "area",
                       "fuente": "provider", "source": "provider", "archivo": "file", "csv": "file", "path": "file",
                       "cargar": "load", "codes": "states", "themes": "kind"})
    def download_ssn_quakes(kind="catalogo", start=None, end=None, days=None, min_mag=None, max_mag=None,
                            min_depth=None, max_depth=None, states=None, area=None, provider="auto", file=None, country=None,
                            load=True):
        from . import background
        from .source_tools import _in_thread
        from ..core import ssn
        if isinstance(kind, list):
            kind = kind[0] if kind else "catalogo"
        kind = {"ultimos": "recientes", "recent": "recientes", "latest": "recientes", "strong": "fuertes",
                "historicos": "fuertes", "catalog": "catalogo", "catálogo": "catalogo"}.get(
            str(kind or "catalogo").lower(), str(kind or "catalogo").lower())
        if kind not in ("recientes", "fuertes", "catalogo"):
            raise ToolError("¿Qué sismos? recientes, fuertes (desde 1900) o catalogo (un periodo).")
        provider = str(provider or "auto").lower()
        mn, mx = _as_float(min_mag, "la magnitud"), _as_float(max_mag, "la magnitud")
        dmin, dmax = _as_float(min_depth, "la profundidad"), _as_float(max_depth, "la profundidad")
        cves = _states(states)
        today = _dt.date.today()
        start, end = _date(start), _date(end, end=True)
        from .quake_regions import with_sea, extent, foreign, SEA_KM
        from ..core import quake_regions as regions
        where, bbox, geom = "México", None, None
        international = False
        if provider == "csn":
            if area or file or cves or (country and regions.iso_code(country) != "CL"):
                raise ToolError("El catálogo histórico del CSN sólo se consulta para Chile por país.")
            country = "Chile"
        if country and ssn.plain(country) not in ("mexico", "mx"):
            iso = regions.iso_code(country)
            if not iso or area or cves or file:
                raise ToolError("Indica un país admitido o una capa de área, sin mezclar filtros de lugar.")
            geom = with_sea(iso)
            where, bbox, international = regions.name(iso), extent(geom), True
        elif area:
            where, bbox, geom = _area(area)
            international = not cves and not file and foreign(geom)
        elif cves:
            from ..core import marco
            where = " y ".join(marco.state(c)["short"] for c in cves)
        if international:
            if provider not in ("auto", "usgs", "csn"):
                raise ToolError("Para esta zona elige USGS o la fuente automática.")
            if provider == "auto":
                provider = "usgs"
            if kind == "recientes":
                days = days or 7
            if kind == "fuertes":
                mn = mn if mn is not None else 5.5
                start = start or "1900-01-01"
            kind = "catalogo"
        if kind == "recientes":
            n = int(days or 7)
            start = start or (today - _dt.timedelta(days=n)).isoformat()
            end = end or today.isoformat()
        elif kind == "catalogo":
            if not start and not end and not file:
                start = (today - _dt.timedelta(days=int(days or 30))).isoformat()
            end = end or today.isoformat()
            start = start or "1900-01-01"
        if end and end > today.isoformat():
            end = today.isoformat()
        if start and end and start > end:
            raise ToolError("La fecha inicial (%s) es posterior a la final (%s)." % (start, end))
        qbox = bbox or ssn.bbox_for(cves)
        root = _root()
        t0 = time.time()
        notes, sources = [], []
        recs = []
        if provider == "csn":
            from ..core import csn
            background._notify(10, "Consulto el catálogo histórico del CSN de Chile…")
            try:
                recs, first, last = _in_thread(lambda: csn.parse(_get(csn.URL, timeout=120), start, end))
            except ValueError as exc:
                raise ToolError(str(exc)) from exc
            if end < first or start > last:
                raise ToolError("El catálogo histórico del CSN abarca de %s a %s. Para otras fechas pide USGS."
                                % (first, last))
            notes.append("Fechas disponibles en el catálogo histórico del CSN de %s a %s. Magnitud MWconv."
                         % (first, last))
            sources.append(csn.CREDIT)
        elif kind == "recientes":
            background._notify(5, "Leo los últimos sismos del SSN…")
            try:
                recs += ssn.parse_rss(_decode(_in_thread(lambda: _get(ssn.RSS_URL, timeout=40))))
                sources.append("SSN (RSS de últimos sismos)")
            except ToolError as exc:
                notes.append("El RSS del SSN no respondió (%s)." % exc)
            try:
                recs += _fetch_fdsn("usgs" if provider == "usgs" else "emsc", start, end, qbox, mn, mx, dmin, dmax)
                sources.append(ssn.CREDIT_USGS if provider == "usgs" else ssn.CREDIT_EMSC)
            except ToolError as exc:
                if not recs:
                    raise
                notes.append("No pude completar con EMSC (%s); van sólo los del RSS." % exc)
            recs = ssn.dedupe(recs)
        elif kind == "fuertes":
            recs = _strong()
            sources.append("SSN, sismos fuertes (%s)" % ssn.STRONG_URL)
        else:
            csv_path = file
            if not csv_path and provider in ("auto", "ssn"):
                query = ssn.catalog_query(start, end, mn, mx, dmin, dmax, cves)
                found = ssn.find_local_csvs(_local_folders(root))
                csv_path = ssn.covering_csv(found, start, end, query)
                if not csv_path and ssn.needs_official(provider, start, mn):
                    csv_path = _official_csv(root, query)
                    if csv_path:
                        notes.append("Bajé el catálogo oficial del SSN (resolviste el captcha): %s." % csv_path)
                    elif provider == "ssn":
                        return _ask_for_csv(root, start, end)
                    else:
                        notes.append("No se bajó el catálogo oficial del SSN (ventana cerrada o sin respuesta): usé "
                                     "las localizaciones del SSN publicadas en EMSC.")
            if csv_path:
                if not os.path.exists(csv_path):
                    raise ToolError("No encuentro el archivo %s." % csv_path)
                background._notify(10, "Leo el catálogo del SSN %s…" % os.path.basename(csv_path))
                with open(csv_path, "rb") as fh:
                    raw = fh.read()
                recs = _in_thread(lambda: ssn.parse_ssn_csv(_decode(raw)))
                sources.append("SSN, catálogo de sismos (%s)" % os.path.basename(csv_path))
                if file is None:
                    notes.append("Usé tu CSV del catálogo del SSN: %s." % csv_path)
            else:
                prov = "usgs" if provider == "usgs" else "emsc"
                s_eff = start
                if prov == "emsc" and int(start[:4]) < ssn.EMSC_SINCE:
                    s_eff = max(start, "%d-01-01" % ssn.EMSC_SINCE)
                    old = ssn.filter_records(_strong(), start, "%d-12-31" % (ssn.EMSC_SINCE - 1), mn, mx, dmin, dmax)
                    recs += old
                    sources.append("SSN, sismos fuertes (antes de %d)" % ssn.EMSC_SINCE)
                    notes.append("Antes de %d sólo hay sismos fuertes (M≥5.5 aprox.) del SSN: no compares esos años "
                                 "con los recientes." % ssn.EMSC_SINCE)
                if s_eff <= end:
                    recs += _fetch_fdsn(prov, s_eff, end, qbox, mn, mx, dmin, dmax, international=international)
                sources.append(ssn.CREDIT_USGS if prov == "usgs" else ssn.CREDIT_EMSC)
                if prov == "emsc" and (mn is None or mn < 3):
                    notes.append("EMSC trae los sismos de M3 o más. Para los más pequeños baja el catálogo completo del "
                                 "SSN en %s (pide un captcha) y deja el CSV en tu carpeta de descargas: lo leo solo."
                                 % ssn.CATALOG_PAGE)
        recs = ssn.filter_records(recs, start, end, mn, mx, dmin, dmax, cves or None,
                                  bbox if not cves else None)
        if geom is not None:
            from qgis.core import QgsGeometry, QgsPointXY
            eng = QgsGeometry.createGeometryEngine(geom.constGet())
            eng.prepareGeometry()

            def inside(r):
                # La geometría del punto debe seguir viva mientras GEOS la lee (si no, QGIS se cierra).
                pt = QgsGeometry.fromPointXY(QgsPointXY(r["longitud"], r["latitud"]))
                return eng.intersects(pt.constGet())
            recs = [r for r in recs if inside(r)]
        if not recs:
            return {"message": "No encontré sismos en %s con esas condiciones (%s). Prueba un periodo más largo o una "
                               "magnitud mínima más baja." % (where, _conditions(start, end, mn, mx, dmin, dmax)),
                    "layers": [], "files": []}
        src = None if international else states_source(root)
        if src and any(not r["cve_ent"] for r in recs):
            background._notify(80, "Ubico cada sismo en su estado…")
            try:
                _in_thread(lambda: assign_states(recs, src))
            except Exception:  # noqa: BLE001 - el estado es un extra: sin él el mapa sigue
                pass
            if cves:
                recs = [r for r in recs if not r["cve_ent"] or r["cve_ent"] in cves]
        recs.sort(key=lambda r: (r["fecha"], r["hora"]))
        folder = os.path.join(root, ssn.FOLDER)
        os.makedirs(folder, exist_ok=True)
        stem = ssn.out_name(kind, start, end, mn, where)
        if provider == "csn":
            stem += "_csn"
        out = os.path.join(folder, stem + ".gpkg")
        name = ssn.layer_name(kind, start, end, mn, where)
        if provider == "csn":
            name += " · CSN"
        _release(out)
        background._notify(88, "Guardo %s sismos…" % "{:,}".format(len(recs)))
        _in_thread(lambda: write_gpkg(recs, out))
        ssn.write_csv(out[:-5] + ".csv", recs)
        info = {"utc": international, "capa": name, "que": {"recientes": "sismos recientes", "fuertes": "sismos fuertes",
                                      "catalogo": "catálogo de sismos"}[kind],
                "zona": where, "periodo": "%s a %s" % (recs[0]["fecha"], recs[-1]["fecha"]),
                "magnitud": _conditions(None, None, mn, mx, None, None), "profundidad":
                    _conditions(None, None, None, None, dmin, dmax), "sismos": len(recs),
                "fuente": "; ".join(sources), "descargado": time.strftime("%Y-%m-%d %H:%M")}
        with open(out[:-5] + ".json", "w", encoding="utf-8") as fh:
            json.dump(info, fh, ensure_ascii=False, indent=1)
        with open(os.path.join(folder, stem + "_" + ssn.README), "w", encoding="utf-8") as fh:
            fh.write(ssn.readme_text(info))
        ids = []
        if str(load).lower() not in ("false", "0", "no"):
            lyr = _add(out, name)
            ids.append(lyr.id())
        s = ssn.summarize(recs)
        lines = [ssn.describe(s, where)]
        if international:
            lines.append("%s · UTC. Epicentros en %s y hasta %d km mar adentro (sin la tierra de países vecinos)." % (provider.upper(), where, SEA_KM))
        lines += ["", "Archivo: %s" % out]
        lines += notes
        rec = ssn.recommendations(s, None, bool(src), where)
        if rec:
            lines += ["", "**Te recomiendo:**"] + ["%d. %s" % (i + 1, x) for i, x in enumerate(rec)]
        lines.append("Fuente: " + "; ".join(x.rstrip(".") for x in sources) + ("." if international else ". " + ssn.CREDIT))
        return {"message": "\n".join(lines), "layers": ids, "files": [out], "count": len(recs),
                "seconds": round(time.time() - t0, 1)}

    def _official_csv(root, query):
        """Ventana con la página del SSN ya llenada: el usuario sólo resuelve el captcha. Ruta del CSV o None."""
        from . import background
        from ..core import ssn
        try:
            from ..ui import ssn_catalog
        except Exception:  # noqa: BLE001 - sin interfaz (pruebas) o sin QtWebEngine
            return None
        if not ssn_catalog.available():
            return None
        background._notify(8, "Te abro el catálogo del SSN: sólo resuelve el captcha…")
        return ssn_catalog.fetch_catalog(query, os.path.join(root, ssn.FOLDER, ssn.CSV_FOLDER))

    def _ask_for_csv(root, start, end):
        from ..core import ssn
        try:
            from qgis.PyQt.QtCore import QUrl
            from qgis.PyQt.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl(ssn.CATALOG_PAGE))
            opened = "Te abrí la página del catálogo del SSN. "
        except Exception:  # noqa: BLE001
            opened = ""
        dest = os.path.join(root, ssn.FOLDER, ssn.CSV_FOLDER)
        os.makedirs(dest, exist_ok=True)
        return {"message": (
            "%sEl catálogo completo del SSN pide resolver un captcha, así que esa parte la haces tú (una vez):\n"
            "1. Pon el periodo%s, la magnitud y los estados que quieras.\n"
            "2. Resuelve el captcha y elige «Descargar CSV».\n"
            "3. Guarda el archivo (SSNMX_catalogo_….csv) en %s o déjalo en tu carpeta Descargas.\n"
            "4. Pídeme otra vez el mapa: lo encuentro y lo leo solo.\n"
            "Si te bastan los sismos de M3 o más, dime «usa EMSC» y los bajo yo sin captcha." % (
                opened, " (%s a %s)" % (start, end) if start and end else "", dest)),
            "layers": [], "files": [], "needs_user": True}

    def _conditions(start, end, mn, mx, dmin, dmax):
        bits = []
        if start and end:
            bits.append("del %s al %s" % (start, end))
        if mn is not None and mx is not None:
            bits.append("magnitud %g a %g" % (mn, mx))
        elif mn is not None:
            bits.append("magnitud %g o más" % mn)
        elif mx is not None:
            bits.append("magnitud hasta %g" % mx)
        if dmin is not None and dmax is not None:
            bits.append("profundidad %g a %g km" % (dmin, dmax))
        elif dmin is not None:
            bits.append("más de %g km de profundidad" % dmin)
        elif dmax is not None:
            bits.append("hasta %g km de profundidad" % dmax)
        return ", ".join(bits) or "sin filtros"

    # ------------------------------------------------------------------ lectura de una capa de sismos
    def _quake_layer(layer):
        from qgis.core import QgsProject, QgsVectorLayer
        if layer:
            lyr = qtools.resolve_layer(layer, vector=True)
            names = [f.name() for f in lyr.fields()]
            if "magnitud" not in names and "mag" not in names:
                raise ToolError("«%s» no parece una capa de sismos (no tiene el campo magnitud)." % lyr.name())
            return lyr
        found = [l for l in QgsProject.instance().mapLayers().values()
                 if isinstance(l, QgsVectorLayer) and l.customProperty(PROP)]
        if found:
            tree = QgsProject.instance().layerTreeRoot()
            order = {n.layerId(): i for i, n in enumerate(tree.findLayers())}
            found.sort(key=lambda l: order.get(l.id(), 999))
            return found[0]
        from ..core import settings, ssn
        got = ssn.downloaded(settings.download_dir()) if settings.download_dir() else []
        if not got:
            raise ToolError("No hay sismos cargados ni descargados. Pídeme, p. ej., «sismos de Oaxaca de 2020 de "
                            "magnitud 4 o más».")
        last = max(got, key=lambda d: d["time"])
        return _add(last["path"], last["name"], zoom=False)

    def _records(lyr, subset=None):
        from ..core import ssn
        recs = []
        req = None
        if subset:
            from qgis.core import QgsFeatureRequest
            req = QgsFeatureRequest().setFilterExpression(subset)
        names = [f.name() for f in lyr.fields()]
        for f in (lyr.getFeatures(req) if req else lyr.getFeatures()):
            g = f.geometry()
            if g is None or g.isEmpty():
                continue

            def v(k, default=None):
                if k not in names:
                    return default
                x = f[k]
                return default if x is None or str(x) == "NULL" else x
            p = g.asPoint()
            fecha = v("fecha", "")
            fecha = fecha.toString("yyyy-MM-dd") if hasattr(fecha, "toString") else str(fecha or "")[:10]
            rec = ssn._record(fecha, str(v("hora", "")), v("latitud", p.y()), v("longitud", p.x()),
                              v("profundidad"), v("magnitud", v("mag")), str(v("referencia", "")),
                              fuente=str(v("fuente", "")), cve=str(v("cve_ent", "") or ""))
            if rec:
                recs.append(rec)
        return recs

    def _filter_expr(min_mag, start, end, states):
        bits = []
        if min_mag is not None:
            bits.append("\"magnitud\" >= %g" % float(min_mag))
        if start:
            bits.append("\"fecha\" >= to_date('%s')" % _date(start))
        if end:
            bits.append("\"fecha\" <= to_date('%s')" % _date(end, end=True))
        cves = _states(states)
        if cves:
            bits.append("\"cve_ent\" IN (%s)" % ",".join("'%s'" % c for c in cves))
        return " AND ".join(bits)

    def _chart_folder():
        from ..core import settings
        folder = os.path.join(settings.data_dir(), "graficas")
        os.makedirs(folder, exist_ok=True)
        return folder

    def _charts(recs, title):
        """PNG: sismos por año y Gutenberg-Richter (log). Devuelve rutas."""
        from ..core import ssn
        from .chart_tools import _mpl_chart, _qt_chart
        s = ssn.summarize(recs)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        paths = []
        years = s["by_year"]
        if years:
            p = os.path.join(_chart_folder(), "sismos_por_anio_%s.png" % stamp)
            labels = [str(y) for y, _n in years]
            values = [n for _y, n in years]
            kind = "lineas" if len(years) > 6 else "barras"
            try:
                _mpl_chart(kind, labels, values, "Sismos por año — %s" % title, p, "Año", "Sismos")
            except ImportError:
                _qt_chart("barras", labels, values, "Sismos por año — %s" % title, p, "Año", "Sismos")
            paths.append(p)
        mags = sorted(r["magnitud"] for r in recs if r["magnitud"] is not None)
        if len(mags) >= 20:
            p = os.path.join(_chart_folder(), "gutenberg_richter_%s.png" % stamp)
            bins = [round(x * 0.1, 1) for x in range(int(mags[0] * 10), int(mags[-1] * 10) + 1)]
            cum = [sum(1 for m in mags if m >= b - 1e-9) for b in bins]
            try:
                import matplotlib
                matplotlib.use("Agg")
                import matplotlib.pyplot as plt
                fig, ax = plt.subplots(figsize=(7, 4.5), dpi=130)
                ax.semilogy(bins, cum, "o", ms=3, color="#b91c1c", label="N(M ≥ m)")
                if s["gr"]:
                    mc, b, _e, n = s["gr"]
                    import math
                    a = math.log10(n) + b * mc
                    xs = [mc, mags[-1]]
                    ax.semilogy(xs, [10 ** (a - b * x) for x in xs], "-", color="#1d4ed8",
                                label="b = %.2f (Mc %.1f)" % (b, mc))
                    ax.axvline(mc, color="#6b7280", ls=":", lw=1)
                ax.set_xlabel("Magnitud")
                ax.set_ylabel("Sismos con magnitud ≥ m")
                ax.set_title("Gutenberg-Richter — %s" % title)
                ax.grid(True, which="both", alpha=0.3)
                ax.legend()
                fig.tight_layout()
                fig.savefig(p)
                plt.close(fig)
                paths.append(p)
            except ImportError:
                pass
        return paths

    def _profile(recs, line, width_km, title):
        """Perfil de profundidad: PNG (distancia vs profundidad) y la línea en el mapa."""
        from ..core import ssn
        a = b = None
        if line:
            a, b = _parse_line(line)
        if a is None:
            ab = ssn.auto_profile_line(recs)
            if not ab:
                raise ToolError("Hacen falta al menos 3 sismos para el perfil.")
            a, b = ab
        pts, L = ssn.profile_points(recs, a, b, float(width_km or 100))
        if len(pts) < 3:
            raise ToolError("Casi no hay sismos a menos de %g km de la línea del perfil; dibuja otra línea o amplía "
                            "el ancho." % float(width_km or 100))
        p = os.path.join(_chart_folder(), "perfil_sismos_%s.png" % time.strftime("%Y%m%d_%H%M%S"))
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(9, 4.2), dpi=130)
            xs = [q[0] for q in pts]
            ys = [q[1] for q in pts]
            ss = [max(4, 2.2 ** ((q[2] or 2) - 0.5)) for q in pts]
            cs = [q[1] for q in pts]
            sc = ax.scatter(xs, ys, s=ss, c=cs, cmap="viridis_r", edgecolors="#333", linewidths=0.3, alpha=0.8)
            ax.invert_yaxis()
            ax.set_xlim(0, L)
            ax.set_xlabel("Distancia a lo largo del perfil (km), de A a B")
            ax.set_ylabel("Profundidad (km)")
            ax.set_title("Perfil de profundidad — %s (±%g km)" % (title, float(width_km or 100)))
            ax.grid(True, alpha=0.3)
            fig.colorbar(sc, ax=ax, label="Profundidad (km)")
            fig.tight_layout()
            fig.savefig(p)
            plt.close(fig)
        except ImportError:
            from .chart_tools import _qt_chart
            _qt_chart("dispersion", [], [], "Perfil de profundidad — %s" % title, p, "Distancia (km)",
                      "Profundidad (km, hacia abajo)", [q[0] for q in pts], [-q[1] for q in pts])
        _line_layer(a, b, title)
        return p, len(pts), L, a, b

    def _parse_line(line):
        """«lon,lat;lon,lat» o una capa de líneas (su primera línea). → ((lon, lat), (lon, lat))."""
        import re
        nums = re.findall(r"-?\d+(?:\.\d+)?", str(line))
        if len(nums) == 4 and ";" in str(line):
            x1, y1, x2, y2 = (float(n) for n in nums)
            if abs(y1) > 90:                    # vino como lat,lon
                x1, y1, x2, y2 = y1, x1, y2, x2
            return (x1, y1), (x2, y2)
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject, QgsWkbTypes
        lyr = qtools.resolve_layer(line, vector=True)
        if lyr.geometryType() != QgsWkbTypes.LineGeometry:
            raise ToolError("Para el perfil dame una capa de LÍNEAS o dos puntos «lon,lat;lon,lat».")
        feats = lyr.selectedFeatures() or list(lyr.getFeatures())
        if not feats:
            raise ToolError("La capa «%s» no tiene líneas." % lyr.name())
        g = feats[0].geometry()
        g.transform(QgsCoordinateTransform(lyr.crs(), QgsCoordinateReferenceSystem("EPSG:4326"),
                                           QgsProject.instance()))
        pts = list(g.vertices())
        return (pts[0].x(), pts[0].y()), (pts[-1].x(), pts[-1].y())

    def _line_layer(a, b, title):
        from qgis.core import (QgsFeature, QgsGeometry, QgsLineSymbol, QgsPointXY, QgsProject, QgsVectorLayer,
                               QgsSingleSymbolRenderer)
        lyr = QgsVectorLayer("LineString?crs=EPSG:4326&field=perfil:string", "Línea del perfil (%s)" % title, "memory")
        f = QgsFeature(lyr.fields())
        f.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(*a), QgsPointXY(*b)]))
        f["perfil"] = "A → B"
        lyr.dataProvider().addFeatures([f])
        sym = QgsLineSymbol.createSimple({"color": "20,20,20", "width": "0.8", "line_style": "dash"})
        lyr.setRenderer(QgsSingleSymbolRenderer(sym))
        proj = QgsProject.instance()
        proj.addMapLayer(lyr, False)
        proj.layerTreeRoot().insertLayer(0, lyr)
        lid = lyr.id()
        qtools._push_undo("línea del perfil", lambda lid=lid: QgsProject.instance().removeMapLayer(lid))

    def _state_map(lyr, recs, title):
        """Coropletas: sismos por estado sobre los contornos del Marco (los baja si no están)."""
        from qgis.core import (QgsClassificationJenks, QgsFillSymbol, QgsGraduatedSymbolRenderer, QgsProject,
                               QgsStyle, QgsVectorLayer)
        from ..core import marco, ssn
        from .source_tools import _in_thread
        root = _root()
        src = states_source(root)
        got = ""
        if not src:
            reg.get("download_marco_geo").func(states=None, levels=["estados"], load=False)
            src = states_source(root)
            got = " (bajé los contornos estatales del Marco Geoestadístico de INEGI)"
        if not src:
            raise ToolError("No pude conseguir los contornos de los estados para el mapa por estado.")
        if any(not r["cve_ent"] for r in recs):
            _in_thread(lambda: assign_states(recs, src))
        counts = {}
        mags = {}
        for r in recs:
            if r["cve_ent"]:
                counts[r["cve_ent"]] = counts.get(r["cve_ent"], 0) + 1
                if r["magnitud"] is not None:
                    mags[r["cve_ent"]] = max(mags.get(r["cve_ent"], -9), r["magnitud"])
        out = os.path.join(root, ssn.FOLDER, "por_estado_%s.gpkg" % ssn.slug(title))
        _release(out)

        def build():
            from osgeo import ogr
            path, layer, key = src
            ds = ogr.Open(path)
            sl = ds.GetLayerByName(layer) if layer else ds.GetLayer(0)
            if os.path.exists(out):
                os.remove(out)
            dst = ogr.GetDriverByName("GPKG").CreateDataSource(out)
            ol = dst.CreateLayer("estados", sl.GetSpatialRef(), ogr.wkbMultiPolygon)
            for nm, tp in (("cve_ent", ogr.OFTString), ("estado", ogr.OFTString), ("sismos", ogr.OFTInteger),
                           ("mag_max", ogr.OFTReal), ("sismos_10mil_km2", ogr.OFTReal)):
                ol.CreateField(ogr.FieldDefn(nm, tp))
            dst.StartTransaction()
            for f in sl:
                g = f.GetGeometryRef()
                if g is None:
                    continue
                cve = str(f.GetField(key) or "")[:2].zfill(2)
                nf = ogr.Feature(ol.GetLayerDefn())
                nf.SetGeometry(ogr.ForceToMultiPolygon(g.Clone()))
                nf.SetField("cve_ent", cve)
                nf.SetField("estado", (marco.state(cve) or {}).get("short", cve))
                nf.SetField("sismos", counts.get(cve, 0))
                if cve in mags:
                    nf.SetField("mag_max", mags[cve])
                area = g.GetArea() / 1e6
                nf.SetField("sismos_10mil_km2", round(counts.get(cve, 0) / area * 10000, 2) if area else 0)
                ol.CreateFeature(nf)
            dst.CommitTransaction()
            dst = ds = None
        _in_thread(build)
        name = "Sismos por estado — %s" % title
        pl = QgsVectorLayer(out + "|layername=estados", name, "ogr")
        sym = QgsFillSymbol.createSimple({"outline_color": "90,90,90", "outline_width": "0.2"})
        r = QgsGraduatedSymbolRenderer("sismos")
        r.setSourceSymbol(sym)
        r.setClassificationMethod(QgsClassificationJenks())
        r.updateClasses(pl, 5)
        ramp = QgsStyle.defaultStyle().colorRamp("YlOrRd")
        if ramp:
            r.updateColorRamp(ramp)
        pl.setRenderer(r)
        proj = QgsProject.instance()
        proj.addMapLayer(pl, False)
        root_node = proj.layerTreeRoot()
        idx = 0
        node = root_node.findLayer(lyr.id())
        if node is not None and node.parent() is root_node:
            idx = root_node.children().index(node) + 1      # debajo de los puntos
        root_node.insertLayer(idx, pl)
        lid = pl.id()
        qtools._push_undo("capa '%s'" % name, lambda lid=lid: QgsProject.instance().removeMapLayer(lid))
        top = sorted(counts.items(), key=lambda kv: -kv[1])[:5]
        return pl, out, got, ", ".join("%s %d" % ((marco.state(c) or {}).get("short", c), n) for c, n in top)

    @reg.tool("make_quake_map",
              "Hace un mapa con una capa de sismos (la más reciente si no se dice): magnitud (círculos por magnitud "
              "coloreados por profundidad), profundidad (color por profundidad), densidad (mapa de calor), estado "
              "(coropletas: sismos por estado), tiempo (color por año y controlador temporal), grafica (sismos por año "
              "y Gutenberg-Richter) o perfil (profundidad vs distancia a lo largo de una línea; line = capa de líneas "
              "o «lon,lat;lon,lat», si no se calcula). Filtros opcionales: min_mag, start, end, states.",
              [Param("layer", "string", "capa de sismos", required=False),
               Param("kind", "string", "magnitud, profundidad, densidad, estado, tiempo, grafica o perfil",
                     required=False, default="magnitud",
                     enum=["magnitud", "profundidad", "densidad", "estado", "tiempo", "grafica", "perfil"]),
               Param("min_mag", "number", "sólo magnitud mayor o igual", required=False),
               Param("start", "string", "desde esta fecha", required=False),
               Param("end", "string", "hasta esta fecha", required=False),
               Param("states", "array", "sólo estos estados", required=False),
               Param("line", "string", "perfil: capa de líneas o «lon,lat;lon,lat»", required=False),
               Param("width_km", "number", "perfil: ancho a cada lado de la línea (km)", required=False, default=100),
               Param("title", "string", "título", required=False)],
              risk="edit",
              aliases={"capa": "layer", "tipo": "kind", "type": "kind", "mapa": "kind", "magnitud_minima": "min_mag",
                       "minmag": "min_mag", "desde": "start", "hasta": "end", "estados": "states",
                       "estado": "states", "linea": "line", "ancho": "width_km", "titulo": "title"})
    def make_quake_map(layer=None, kind="magnitud", min_mag=None, start=None, end=None, states=None, line=None,
                       width_km=100, title=None):
        from qgis.core import QgsProject, QgsVectorLayer
        from ..core import ssn
        kind = {"magnitude": "magnitud", "epicentros": "magnitud", "puntos": "magnitud", "depth": "profundidad",
                "calor": "densidad", "heatmap": "densidad", "density": "densidad", "kernel": "densidad",
                "estados": "estado", "state": "estado", "coropletas": "estado", "time": "tiempo", "anio": "tiempo",
                "años": "tiempo", "temporal": "tiempo", "graficas": "grafica", "chart": "grafica",
                "gutenberg": "grafica", "profile": "perfil", "corte": "perfil", "seccion": "perfil"}.get(
            str(kind or "magnitud").lower(), str(kind or "magnitud").lower())
        if kind not in ("magnitud", "profundidad", "densidad", "estado", "tiempo", "grafica", "perfil"):
            raise ToolError("Tipo de mapa de sismos desconocido «%s»: magnitud, profundidad, densidad, estado, tiempo, "
                            "grafica o perfil." % kind)
        base = _quake_layer(layer)
        expr = _filter_expr(_as_float(min_mag, "la magnitud"), start, end, states)
        recs = _records(base, expr or None)
        if not recs:
            raise ToolError("Con esos filtros no queda ningún sismo en «%s»." % base.name())
        ttl = title or base.name()
        target = base
        if expr and kind not in ("grafica", "perfil", "estado"):
            target = QgsVectorLayer(base.source(), "%s — %s" % (base.name(), expr.replace("\"", "")), "ogr")
            target.setSubsetString(expr)
            target.setCustomProperty(PROP, "1")
            proj = QgsProject.instance()
            proj.addMapLayer(target, False)
            proj.layerTreeRoot().insertLayer(0, target)
            lid = target.id()
            qtools._push_undo("capa filtrada", lambda lid=lid: QgsProject.instance().removeMapLayer(lid))
        msg, images, extra = "", [], []
        s = ssn.summarize(recs)
        if kind == "magnitud":
            style_magnitude(target, sized=True)
            msg = ("Mapa por magnitud de «%s»: el tamaño crece con la magnitud y el color dice la profundidad (rojo = "
                   "someros, azul = intermedios). Los grandes van abajo para que no tapen a los chicos." % target.name())
        elif kind == "profundidad":
            style_magnitude(target, sized=False)
            msg = "Mapa por profundidad de «%s» (%s)." % (target.name(), ", ".join(
                "%s: %d" % (k, v) for k, v in s["by_depth"]))
        elif kind == "densidad":
            style_density(target)
            msg = ("Mapa de densidad (calor) de «%s»: lo más claro es donde se concentran los epicentros. El radio es "
                   "de 9 mm en pantalla; al acercarte se ve el detalle." % target.name())
        elif kind == "tiempo":
            style_years(target)
            images = _charts(recs, ttl)[:1]
            msg = ("Mapa por año de «%s» (colores de los más viejos a los más nuevos). Activé el tiempo de la capa: "
                   "abre Ver › Paneles › Controlador temporal para animarlo." % target.name())
        elif kind == "grafica":
            images = _charts(recs, ttl)
            msg = "Hice %d gráfica(s) de «%s»: sismos por año%s." % (
                len(images), ttl, " y Gutenberg-Richter (frecuencia acumulada por magnitud)" if len(images) > 1 else "")
        elif kind == "estado":
            if s.get("sources") in (["USGS"], ["CSN"]) and not any(r["cve_ent"] for r in recs):
                raise ToolError("El mapa por entidad sólo está disponible para estados de México.")
            pl, out, got, top = _state_map(base, recs, ttl)
            msg = "Mapa de sismos por estado%s: «%s». Más sismos: %s. Archivo: %s" % (got, pl.name(), top, out)
        elif kind == "perfil":
            p, n, L, a, b = _profile(recs, line, width_km, ttl)
            images = [p]
            msg = ("Perfil de profundidad de %d sismos a lo largo de %.0f km (A = %.2f, %.2f → B = %.2f, %.2f; ±%g km). "
                   "Puse la línea en el mapa. Si los sismos se hunden de A hacia B, estás viendo la placa que subduce."
                   % (n, L, a[1], a[0], b[1], b[0], float(width_km or 100)))
        rec = ssn.recommendations(s, kind, bool(states_source(_root())) if kind == "estado" else False)
        if rec:
            extra = ["", "**Siguiente paso sugerido:**"] + ["- " + x for x in rec[:3]]
        out = {"message": "\n".join([msg] + extra), "layer": target.name()}
        if images:
            out["image"] = images[0]
            out["images"] = images
            out["message"] += "\nGráficas: " + ", ".join(images)
        return out

    @reg.tool("quake_summary",
              "Resume una capa de sismos (la más reciente si no se dice): cuántos, periodo, el mayor, por estado, por "
              "profundidad y magnitud, completitud y valor b de Gutenberg-Richter, sismos de M5+ por año, y recomienda "
              "qué mapas o análisis hacer.",
              [Param("layer", "string", "capa de sismos", required=False),
               Param("min_mag", "number", "sólo magnitud mayor o igual", required=False),
               Param("states", "array", "sólo estos estados", required=False)],
              risk="read", aliases={"capa": "layer", "estado": "states", "estados": "states"})
    def quake_summary(layer=None, min_mag=None, states=None):
        from ..core import ssn
        lyr = _quake_layer(layer)
        recs = _records(lyr, _filter_expr(_as_float(min_mag, "la magnitud"), None, None, states) or None)
        s = ssn.summarize(recs)
        src = states_source(_root())
        lines = ["**%s**" % lyr.name(), ssn.describe(s, "la capa")]
        rec = ssn.recommendations(s, None, bool(src))
        if rec:
            lines += ["", "**Te recomiendo:**"] + ["%d. %s" % (i + 1, x) for i, x in enumerate(rec)]
        return {"message": "\n".join(lines), "count": s.get("n", 0)}

    @reg.tool("list_ssn_downloads", "Lista los sismos del SSN ya descargados (capas en «SSN_Sismos»).", [],
              risk="read")
    def list_ssn_downloads():
        from ..core import settings, ssn
        root = settings.download_dir()
        got = ssn.downloaded(root) if root else []
        csvs = ssn.find_local_csvs([os.path.join(root, ssn.FOLDER, ssn.CSV_FOLDER), os.path.join(root, ssn.FOLDER),
                                    root]) if root else []
        if not got and not csvs:
            return {"message": "Todavía no hay sismos descargados. Pídeme, p. ej., «los sismos de esta semana» o «sismos "
                               "de Guerrero de 2010 a 2020 de magnitud 4 o más».", "items": []}
        lines = ["Sismos descargados (%s):" % os.path.join(root, ssn.FOLDER), ""]
        lines += ["- **%s** — %s sismos — %s" % (d["name"], d["n"], d["path"]) for d in
                  sorted(got, key=lambda d: -d["time"])]
        if csvs:
            lines += ["", "CSV del catálogo del SSN que puedo leer:"] + ["- %s" % p for p, _per in csvs]
        return {"message": "\n".join(lines), "items": [d["name"] for d in got]}

    return reg
