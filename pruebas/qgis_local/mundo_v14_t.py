"""Buscador mundial (2.60.0) sin Internet: un servidor local hace de WMS, WFS, OGC API, ArcGIS, STAC, CKAN y de archivos
con lectura por partes. Los recortes, conteos y capas son los de verdad."""
import http.server
import json
import os
import re
import shutil
import sys
import threading
import traceback
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
sys.path.insert(0, os.environ.get("OWEN_PLUGINS", os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))))
import numpy as np
from osgeo import gdal, ogr, osr
from qgis.core import QgsApplication, QgsCoordinateReferenceSystem, QgsProject, QgsRectangle
from qgis.gui import QgsMapCanvas

app = QgsApplication([], True)
app.initQgis()
gdal.UseExceptions()
from owen.core import i18n, map_review, services, world_catalog, world_data as data
i18n._STATE["lang"] = "es"
from owen.tools import source_tools, world_fetch, world_tools, world_zone
from owen.tools.registry import ToolError, ToolRegistry

ROOT = "/tmp/owen_mundo_v14"
shutil.rmtree(ROOT, ignore_errors=True)
os.makedirs(ROOT + "/www")
good = bad = 0


def check(name, value, extra=""):
    global good, bad
    good, bad = good + bool(value), bad + (not value)
    print("OK" if value else "MAL", name, "" if value else str(extra)[:600], flush=True)


# ------------------------------------------------------------------ servidor
PT = [{"type": "Feature", "id": "sitios.%d" % i, "properties": {"nombre": "Sitio %d" % i, "valor": i},
       "geometry": {"type": "Point", "coordinates": [-98.3 + i * 0.01, 26.05]}} for i in range(5)]
WMS = """<?xml version="1.0"?><!DOCTYPE WMT_MS_Capabilities SYSTEM "http://x/capabilities_1_1_1.dtd"><WMT_MS_Capabilities version="1.1.1"><Service><Name>OGC:WMS</Name><Title>Prueba</Title>
<OnlineResource xmlns:xlink="http://www.w3.org/1999/xlink" xlink:href="{u}"/></Service><Capability><Request><GetCapabilities><Format>text/xml</Format><DCPType><HTTP><Get><OnlineResource xmlns:xlink="http://www.w3.org/1999/xlink" xlink:href="{u}?"/></Get></HTTP></DCPType></GetCapabilities>
<GetMap><Format>image/jpeg</Format><Format>image/png</Format><DCPType><HTTP><Get><OnlineResource xmlns:xlink="http://www.w3.org/1999/xlink" xlink:href="{u}?"/></Get></HTTP></DCPType></GetMap></Request>
<Layer><Title>Raíz</Title><SRS>EPSG:4326 EPSG:3857</SRS><LatLonBoundingBox minx="-118" miny="14" maxx="-86" maxy="33"/><BoundingBox SRS="EPSG:4326" minx="-118" miny="14" maxx="-86" maxy="33"/>
<Layer><Title>Hidrografía</Title><Layer><Name>rios</Name><Title>Ríos principales</Title></Layer><Layer><Name>lagos</Name><Title>Lagos</Title></Layer></Layer></Layer></Capability></WMT_MS_Capabilities>"""
WFS = """<?xml version="1.0"?><WFS_Capabilities version="1.1.0" xmlns="http://www.opengis.net/wfs" xmlns:ows="http://www.opengis.net/ows" xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:ogc="http://www.opengis.net/ogc">
<ows:ServiceIdentification><ows:ServiceType>WFS</ows:ServiceType><ows:ServiceTypeVersion>1.1.0</ows:ServiceTypeVersion></ows:ServiceIdentification>
<ows:OperationsMetadata><ows:Operation name="GetFeature"><ows:DCP><ows:HTTP><ows:Get xlink:href="{u}?"/></ows:HTTP></ows:DCP></ows:Operation></ows:OperationsMetadata>
<FeatureTypeList><FeatureType><Name>sitios</Name><Title>Sitios de muestreo</Title><DefaultSRS>urn:ogc:def:crs:EPSG::4326</DefaultSRS><ows:WGS84BoundingBox><ows:LowerCorner>-99 25</ows:LowerCorner><ows:UpperCorner>-98 27</ows:UpperCorner></ows:WGS84BoundingBox></FeatureType></FeatureTypeList></WFS_Capabilities>"""
XSD = """<?xml version="1.0"?><xsd:schema xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:gml="http://www.opengis.net/gml" targetNamespace="x" xmlns:x="x"><xsd:element name="sitios" type="x:sitiosType" substitutionGroup="gml:_Feature"/>
<xsd:complexType name="sitiosType"><xsd:complexContent><xsd:extension base="gml:AbstractFeatureType"><xsd:sequence><xsd:element name="nombre" type="xsd:string"/><xsd:element name="geom" type="gml:PointPropertyType"/></xsd:sequence></xsd:extension></xsd:complexContent></xsd:complexType></xsd:schema>"""
GML = """<?xml version="1.0"?><wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs" xmlns:gml="http://www.opengis.net/gml" xmlns:x="x" numberOfFeatures="2">
<gml:featureMember><x:sitios gml:id="s.1"><x:nombre>A</x:nombre><x:geom><gml:Point srsName="urn:ogc:def:crs:EPSG::4326"><gml:pos>26.05 -98.3</gml:pos></gml:Point></x:geom></x:sitios></gml:featureMember>
<gml:featureMember><x:sitios gml:id="s.2"><x:nombre>B</x:nombre><x:geom><gml:Point srsName="urn:ogc:def:crs:EPSG::4326"><gml:pos>26.06 -98.2</gml:pos></gml:Point></x:geom></x:sitios></gml:featureMember></wfs:FeatureCollection>"""


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def out(self, body, kind="application/json", code=200, extra=()):
        raw = body if isinstance(body, bytes) else (json.dumps(body) if not isinstance(body, str) else body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        u = urlsplit(self.path)
        q = {k.lower(): v[0] for k, v in parse_qs(u.query).items()}
        path, me = u.path.rstrip("/"), URL + u.path.rstrip("/")
        if path.startswith("/www/"):
            file = ROOT + path
            if not os.path.isfile(file):
                return self.out("no", "text/plain", 404)
            size, rng = os.path.getsize(file), re.match(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            a = int(rng[1]) if rng else 0
            b = min(size - 1, int(rng[2]) if rng and rng[2] else size - 1)
            if a >= size:
                return self.out("", "text/plain", 416)
            with open(file, "rb") as fh:
                fh.seek(a)
                raw = fh.read(b - a + 1)
            return self.out(raw, "application/octet-stream", 206 if rng else 200,
                            [("Accept-Ranges", "bytes")] + ([("Content-Range", "bytes %d-%d/%d" % (a, b, size))] if rng else []))
        if path == "/wms":
            if q.get("request", "").lower() == "getcapabilities" and q.get("service") == "WMS":
                return self.out(WMS.replace("{u}", me), "text/xml")
            return self.out("<html>nada</html>", "text/html", 400)
        if path == "/wfs":
            r = q.get("request", "").lower()
            if q.get("service", "").upper() != "WFS":
                return self.out("<ServiceExceptionReport/>", "text/xml")
            return self.out(WFS.replace("{u}", me) if r == "getcapabilities" else XSD if r == "describefeaturetype" else GML, "text/xml")
        if path.startswith("/ogcapi"):
            links = [{"rel": "service-desc", "href": URL + "/ogcapi/api", "type": "application/vnd.oai.openapi+json;version=3.0"},
                     {"rel": "conformance", "href": URL + "/ogcapi/conformance", "type": "application/json"},
                     {"rel": "data", "href": URL + "/ogcapi/collections", "type": "application/json"}]
            col = {"id": "sitios", "title": "Sitios", "itemType": "feature", "extent": {"spatial": {"bbox": [[-99, 25, -98, 27]]}},
                   "links": [{"rel": "items", "href": URL + "/ogcapi/collections/sitios/items", "type": "application/geo+json"}]}
            if path.endswith("/api"):
                return self.out({"openapi": "3.0.2", "info": {"title": "x", "version": "1"}, "paths": {}},
                                "application/vnd.oai.openapi+json;version=3.0")
            if path.endswith("/items"):
                return self.out({"type": "FeatureCollection", "features": PT, "links": []}, "application/geo+json")
            if path.endswith("/conformance"):
                return self.out({"conformsTo": ["http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/core",
                                                "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/geojson"]})
            if path.endswith("/collections/sitios"):
                return self.out(col)
            return self.out({"title": "x", "links": links} if path == "/ogcapi" else {"links": links, "collections": [col]})
        if path.startswith("/arcgis/rest/services"):
            layer = {"id": 0, "name": "Pozos", "type": "Feature Layer", "geometryType": "esriGeometryPoint", "currentVersion": 10.9,
                     "objectIdField": "OBJECTID", "maxRecordCount": 1000, "capabilities": "Query", "supportsPagination": True,
                     "extent": {"xmin": -99, "ymin": 25, "xmax": -98, "ymax": 27, "spatialReference": {"wkid": 4326}},
                     "fields": [{"name": "OBJECTID", "type": "esriFieldTypeOID"}, {"name": "nombre", "type": "esriFieldTypeString"}]}
            if path.endswith("/query"):
                if q.get("returnidsonly") == "true":
                    return self.out({"objectIdFieldName": "OBJECTID", "objectIds": [1, 2]})
                if q.get("returncountonly") == "true":
                    return self.out({"count": 2})
                return self.out({"objectIdFieldName": "OBJECTID", "geometryType": "esriGeometryPoint", "spatialReference": {"wkid": 4326},
                                 "features": [{"attributes": {"OBJECTID": i, "nombre": "P"}, "geometry": {"x": -98.3, "y": 26 + i / 10}}
                                              for i in (1, 2)]})
            if path.endswith("/FeatureServer/0"):
                return self.out(layer)
            if path.endswith("/FeatureServer"):
                return self.out({"layers": [{"id": 0, "name": "Pozos", "geometryType": "esriGeometryPoint"}, {"id": 1, "name": "Norias",
                                                                                                          "geometryType": "esriGeometryPoint"}]})
            if path.endswith("/privado/MapServer"):
                return self.out({"error": {"code": 499, "message": "Token Required"}})
            return self.out({"currentVersion": 10.9, "folders": [], "services": [{"name": "Agua", "type": "FeatureServer"}]})
        if path.startswith("/stac"):
            if path.endswith("/search"):
                return self.out({"type": "FeatureCollection", "features": [
                    {"id": "E%d" % c, "properties": {"datetime": "2026-0%d-01T00:00:00Z" % (c % 9 + 1), "eo:cloud_cover": c},
                     "assets": {"visual": {"href": URL + "/www/lluvia.tif", "type": "image/tiff; application=geotiff; profile=cloud-optimized",
                                           "roles": ["visual"]}, "thumbnail": {"href": URL + "/t.jpg", "type": "image/jpeg"}}} for c in (40, 3)]})
            if path.endswith("/collections"):
                return self.out({"collections": [{"id": "escenas", "stac_version": "1.0.0", "title": "Escenas",
                                                  "extent": {"temporal": {"interval": [["2016-01-01T00:00:00Z", None]]}}}]})
            return self.out({"type": "Catalog", "id": "c", "stac_version": "1.0.0", "conformsTo": ["https://api.stacspec.org/v1.0.0/core"],
                             "links": []})
        if path == "/ckan/api/3/action/package_search":
            rows = [{"title": "Hospitales", "license_title": "CC BY", "resources": [
                {"name": "Hospitales GeoJSON", "format": "GeoJSON", "url": URL + "/www/sitios.geojson", "last_modified": "2026-02-01T00:00"},
                {"name": "manual", "format": "PDF", "url": URL + "/m.pdf"}]}]
            return self.out({"success": True, "result": {"count": 1, "results": rows if "hospital" in q.get("q", "") else []}})
        if path == "/peligro":
            return self.out('<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "y">]><a>&x;</a>', "text/xml")
        return self.out("<html><body>Página</body></html>", "text/html", 200 if path == "/pagina.geojson" else 404)


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
URL = "http://127.0.0.1:%d" % server.server_port
threading.Thread(target=server.serve_forever, daemon=True).start()

# ------------------------------------------------------------------ datos falsos con números conocidos
WWW = URL + "/www/"


def raster(name, array, x0, y0, size, epsg, nodata=None, kind=gdal.GDT_Byte):
    ds = gdal.GetDriverByName("GTiff").Create(ROOT + "/www/" + name, array.shape[1], array.shape[0], 1, kind, ["TILED=YES", "COMPRESS=DEFLATE"])
    ds.SetGeoTransform((x0, size, 0, y0, 0, -size))
    s = osr.SpatialReference()
    s.ImportFromEPSG(epsg)
    ds.SetProjection(s.ExportToWkt())
    if nodata is not None:
        ds.GetRasterBand(1).SetNoDataValue(nodata)
    ds.GetRasterBand(1).WriteArray(array)
    ds = None


# 14R: cuadro de 4 × 4 km en UTM 14N; mitad cultivo y mitad construido; en 2025, 100 filas de cultivo pasan a construido
X0, Y0 = 570000, 2884000
a = np.full((400, 400), 5, "uint8")
a[:, 200:] = 7
b = a.copy()
b[:100, :200] = 7
b[399, 0] = 10
raster("14R_2017.tif", a, X0, Y0, 10, 32614, 0)
raster("14R_2025.tif", b, X0, Y0, 10, 32614, 0)
g = np.zeros((400, 400), "uint8") + 50
raster("cover.tif", g, -98.4, 26.1, 0.00025, 4326)
lo = np.zeros((400, 400), "uint8")
lo[:100] = 5
lo[100:150] = 20
raster("loss.tif", lo, -98.4, 26.1, 0.00025, 4326)
w = np.zeros((400, 400), "uint8")
w[:200] = 100
raster("water.tif", w, -98.4, 26.1, 0.00025, 4326, 255)
raster("lluvia.tif", w, -98.4, 26.1, 0.00025, 4326)
p = np.full((360, 360), np.nan)
p[100:200, 100:200] = 2.0
raster("people.tif", p, -98.4, 26.1, 1 / 3600, 4326, float("nan"), gdal.GDT_Float64)
raster("light.tif", np.full((40, 40), 12.5, "float32"), -98.5, 26.2, 1 / 240, 4326, None, gdal.GDT_Float32)
with open(ROOT + "/www/sitios.geojson", "w") as fh:
    json.dump({"type": "FeatureCollection", "features": PT}, fh)

data.land_urls = lambda box, year=None, there=None: (year or 2025, [WWW + "14R_%d.tif" % (year or 2025)])
data.forest_urls = lambda box, read=None: (2025, [WWW + "cover.tif"], [WWW + "loss.tif"])
data.water_urls = lambda box: [WWW + "water.tif", WWW + "no_existe.tif"]
data.light_url = lambda year=None, month=None, read=None: ("2025-06", WWW + "light.tif")
data.PEOPLE = WWW + "people.tif"
have_tiles = gdal.GetDriverByName("PMTiles") is not None
if have_tiles:
    ds = gdal.GetDriverByName("PMTiles").Create(ROOT + "/www/lugares.pmtiles", 0, 0, 0, gdal.GDT_Unknown,
                                                options=["MINZOOM=14", "MAXZOOM=14", "NAME=x"])
    merc = osr.SpatialReference()
    merc.ImportFromEPSG(4326)
    merc.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    lyr = ds.CreateLayer("place", merc, ogr.wkbPoint)
    for f in ("id", "@name", "basic_category", "taxonomy", "addresses", "phones", "websites"):
        lyr.CreateField(ogr.FieldDefn(f))
    for i, cat in enumerate(["pharmacy", "pharmacy", "parking", "park", "pharmacy"]):
        f = ogr.Feature(lyr.GetLayerDefn())
        f.SetField("id", "p%d" % i)
        f.SetField("@name", "Lugar %d" % i)
        f.SetField("basic_category", cat)
        f.SetField("addresses", json.dumps([{"freeform": "Calle 1", "locality": "Reynosa"}]))
        f.SetGeometry(ogr.CreateGeometryFromWkt("POINT(%f 26.05)" % (-98.3 + (i if i < 4 else 90) * 0.001)))
        lyr.CreateFeature(f)
    f = lyr = ds = None
    data.overture_url = lambda theme, read=None: (WWW + "lugares.pmtiles", "2026-12-16")

# ------------------------------------------------------------------ Owen
reg, project = ToolRegistry(), QgsProject.instance()
canvas = QgsMapCanvas()
canvas.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
canvas.resize(400, 400)
canvas.setExtent(QgsRectangle(-98.38, 26.02, -98.32, 26.08))
undo = []
q = SimpleNamespace(registry=reg, project=project, mark_result=lambda l: None, _push_undo=lambda name, fn: undo.append(fn),
                    active_canvas=lambda: canvas)
world_tools.register(q)
source_tools.ask_download_dir = lambda *a, **k: ROOT + "/descargas"


def run(tool, **args):
    return reg.execute(tool, args)


def fails(tool, **args):
    try:
        return "SIN ERROR " + str(run(tool, **args))
    except ToolError as exc:
        return str(exc)


try:
    square = (X0, Y0 - 4000, X0 + 4000, Y0)
    tr = osr.CoordinateTransformation(world_fetch._srs(32614), world_fetch._srs(4326))
    corners = [tr.TransformPoint(x, y)[:2] for x, y in ((X0 + 500, Y0 - 3500), (X0 + 3500, Y0 - 500))]
    box = "%f,%f,%f,%f" % (corners[0][0], corners[0][1], corners[1][0], corners[1][1])
    r = run("download_world_data", source="cobertura", zone=box, year=2025, year2=2017)
    check("cobertura: tres capas (cambios, 2025, 2017)", len(r["layers"]) == 3 and "2017 a 2025" in r["message"], r)
    m = re.search(r"Construido: de ([\d,.]+) a ([\d,.]+) ha", r["message"])
    before, after = (float(x.replace(",", "")) for x in m.groups())
    check("cobertura: la ganancia coincide con lo sembrado", abs((after - before) - 150 * 50 / 100 * 1.0) < 6, (before, after))
    stats = world_fetch.counts(r["paths"][-1])
    check("mapa de cambios: sólo «se construyó»", set(stats) <= {0, 1} and stats.get(1, 0) > 6000, stats)
    check("sin archivos a medias", not [f for f in os.listdir(os.path.dirname(r["paths"][0])) if "parte" in f])
    note = json.load(open(r["paths"][0].replace(".tif", ".json"), encoding="utf-8"))
    check("nota con fuente y licencia", "CC BY 4.0" in note["fuente"] and note["licencia"] == "CC BY 4.0", note)
    credits = map_review.guess_sources([{"name": "x", "source": r["paths"][0], "provider": "gdal"}])
    check("el mapa cita la fuente", len(credits) == 1 and "Impact Observatory" in credits[0], credits)
    n = len(project.mapLayers())
    undo[-1]()
    check("un solo deshacer quita las tres", len(project.mapLayers()) == n - 3)

    Z = "-98.39,26.01,-98.31,26.09"
    r = run("download_world_data", source="bosque", zone=Z)
    v = re.search(r"perdió ([\d,]+) ha", r["message"])
    base = re.search(r"tenía ([\d,]+) ha", r["message"])
    share = float(v[1].replace(",", "")) / float(base[1].replace(",", ""))
    check("bosque: 110 de 320 filas perdidas", abs(share - 110 / 320) < 0.02, r["message"])
    r2 = run("download_world_data", source="bosque", zone=Z, year=2015, year2=2025, load=False)
    v2 = float(re.search(r"perdió ([\d,]+) ha", r2["message"])[1].replace(",", ""))
    check("bosque: el periodo cuenta sólo esos años", 0.4 < v2 / float(v[1].replace(",", "")) < 0.5 and not r2["layers"], r2["message"])
    r = run("download_world_data", source="agua_superficial", zone=Z)
    check("agua: el cuadrante que no existe no estorba", "casi siempre" in r["message"] and ": 0 ha" in r["message"], r["message"])
    r = run("download_world_data", source="poblacion_malla", zone="-98.4,26.0,-98.3,26.1")
    check("población: la suma no cambia al recortar", "20,000 personas" in r["message"], r["message"])
    r = run("download_world_data", source="poblacion_malla", zone="26.0583, -98.3583, 300 m", load=False)
    cells = 2 * 3.14159 * 300 ** 2 / (30.9 * 27.8)
    got = float(re.search(r"unas ([\d,.]+) personas", r["message"])[1].replace(",", ""))
    check("población: círculo en metros", abs(got - cells) / cells < 0.08, (got, cells))
    check("población: sin datos se dice y no deja archivo", "no tiene población" in fails("download_world_data", source="poblacion_malla",
                                                                                          zone="-98.4,26.09,-98.38,26.099"))
    r = run("download_world_data", source="luz_nocturna", zone=Z)
    check("luz: promedio", "brillo medio 12.5" in r["message"], r["message"])
    check("zona enorme se rechaza antes de bajar", "demasiado" in fails("download_world_data", source="cobertura", zone="-110,15,-90,30"))
    check("rectángulo al revés", "oeste, sur" in fails("download_world_data", source="cobertura", zone="-98,26,-99,25"))
    check("mes imposible", "1 a 12" in fails("download_world_data", source="luz_nocturna", zone=Z, month=13))
    check("vista del mapa", "vista del mapa" in run("download_world_data", source="luz_nocturna", zone="vista", load=False)["message"])
    if have_tiles:
        r = run("download_world_data", source="lugares", zone="-98.31,26.0,-98.28,26.1", category="farmacias")
        check("lugares: sólo farmacias y sólo en la zona", "2 elementos" in r["message"] and r["layers"], r["message"])
        lyr = project.mapLayersByName(r["layers"][0])[0]
        f = next(lyr.getFeatures())
        check("lugares: dirección legible", f["direccion"] == "Calle 1, Reynosa" and lyr.crs().authid() == "EPSG:32614", f.attributes())
        r = run("download_world_data", source="lugares", zone="-98.31,26.0,-98.28,26.1", category="parques")
        check("«park» no es «parking»", "1 elementos" in r["message"], r["message"])
        check("categoría desconocida", "farmacias" in fails("download_world_data", source="lugares", zone=Z, category="volcanes"))
        check("zona vacía no deja archivo", "no tiene" in fails("download_world_data", source="lugares", zone="-97,26,-96.98,26.02"))

    from owen.tools import background
    before = set(os.listdir(ROOT + "/descargas/Mundo_Datos/luz_nocturna"))
    background._cancel_requested = True
    check("Detener", "Detuve" in fails("download_world_data", source="luz_nocturna", zone=Z))
    background.reset_cancel()
    check("Detener no deja archivos", set(os.listdir(ROOT + "/descargas/Mundo_Datos/luz_nocturna")) == before)

    # zonas
    check("país por su nombre", world_zone.resolve(q, "Perú").iso == "PE" and world_zone.resolve(q, "colombia").iso == "CO")
    check("México no es el Estado de México", world_zone.resolve(q, "México").iso == "MX")
    c = world_zone.resolve(q, "26.08, -98.28, 5 km")
    check("país del centro", c.iso == "MX" and abs((c.box[3] - c.box[1]) * 110.8 - 10) < 0.1, c.box)
    check("latitud y longitud al revés", "latitud" in fails("download_world_data", source="luz_nocturna", zone="-98.28, 26.08, 5 km"))
    from owen.tools import geocode_tools
    from unittest.mock import patch
    shape = {"type": "Polygon", "coordinates": [[[-98.4, 26], [-98.2, 26], [-98.2, 26.1], [-98.4, 26]]]}
    with patch.object(geocode_tools, "_get", return_value=json.dumps([{"name": "Reynosa", "display_name": "Reynosa, Tamaulipas, México",
                                                                       "lat": "26.05", "lon": "-98.3", "geojson": shape,
                                                                       "address": {"country_code": "mx"}}])):
        z = world_zone.resolve(q, "Reynosa")
        check("lugar por nombre: su contorno y cuál se usó", z.iso == "MX" and "Tamaulipas, México" in z.note, z.note)
        z = world_zone.resolve(q, "a 2 km de Reynosa")
        check("a 2 km de un lugar", z.name == "2 km alrededor de Reynosa", z.name)

    # catálogo
    r = run("find_data_sources", topic="población", zone=Z, year=2025)
    check("buscar: censo y cuadrículas", r["sources"][0] in ("worldpop", "inegi_censo", "ghsl") and "hrsl" in r["sources"], r)
    r = run("find_data_sources", topic="poblacion", zone="Perú")
    check("buscar en otro país no ofrece INEGI", "inegi_censo" not in r["sources"], r["sources"])
    r = run("compare_data_sources", sources=["censo 2020", "hrsl"])
    check("comparar avisa conteo contra estimación", "conteo oficial y la otra una estimación" in r["message"], r["message"])

    # servicios
    r = run("connect_data_service", url=URL + "/wms")
    check("WMS: enumera sus capas", "WMS con 2 capas" in r["message"] and "1. Ríos principales" in r["message"], r["message"])
    r = run("connect_data_service", layer="la 2")
    check("WMS: abre la segunda", r["layers"] == ["Lagos"] and project.mapLayersByName("Lagos")[0].providerType() == "wms", r)
    r = run("connect_data_service", url=URL + "/wfs")
    lyr = project.mapLayersByName("Sitios de muestreo")
    check("WFS: una sola capa se abre directo", r["layers"] == ["Sitios de muestreo"] and lyr[0].isValid(), r)
    check("WFS: trae sus elementos", len(list(lyr[0].getFeatures())) == 2, lyr[0].featureCount())
    r = run("connect_data_service", url=URL + "/ogcapi/collections")
    lyr = project.mapLayersByName("Sitios")
    check("OGC API: trae sus elementos", lyr and len(list(lyr[0].getFeatures())) == 5, r)
    r = run("connect_data_service", url=URL + "/arcgis/rest/services")
    check("ArcGIS: carpeta con un servicio entra en él", "2 capas" in r["message"] and "Norias" in r["message"], r["message"])
    r = run("connect_data_service", layer="Pozos")
    lyr = project.mapLayersByName("Pozos")
    check("ArcGIS: abre por nombre", lyr and lyr[0].isValid() and len(list(lyr[0].getFeatures())) == 2, r)
    check("ArcGIS con sesión", "iniciar sesión" in fails("connect_data_service", url=URL + "/arcgis/rest/services/privado/MapServer"))
    r = run("connect_data_service", url=URL + "/stac", layer="escenas", zone=Z)
    check("STAC: primero la menos nublada", r["message"].index("E3 ·") < r["message"].index("E40 ·"), r["message"])
    r = run("connect_data_service", layer="1")
    check("STAC: abre la imagen en línea", project.mapLayersByName(r["layers"][0])[0].width() == 400, r)
    services.PORTALS["hdx"] = ("Portal", URL + "/ckan/")
    r = run("search_open_portal", text="hospitales")
    check("CKAN: sólo archivos geográficos", "Hospitales" in r["message"] and "PDF" not in r["message"], r["message"])
    check("CKAN: se reconoce por su dirección", "portal de datos CKAN" in run("connect_data_service", url=URL + "/ckan/dataset")["message"])
    r = run("connect_data_service", url=URL + "/ckan/dataset", layer="hospitales")
    r = run("connect_data_service", layer="1")
    check("CKAN: baja y abre", "Mundo_Datos" in r["message"] and project.mapLayersByName(r["layers"][0])[0].featureCount() == 5, r)
    check("CKAN: nada encontrado", "no tiene archivos" in run("search_open_portal", text="zzz")["message"])
    check("página web en vez de datos", "página web" in fails("connect_data_service", url=URL + "/pagina.geojson"))
    check("XML con entidades se rechaza", "no es seguro" in fails("connect_data_service", url=URL + "/peligro"))
    check("dirección con contraseña", "contraseña" in fails("connect_data_service", url="https://a:b@x.org/wms"))
    check("sólo http", "http" in fails("connect_data_service", url="file:///etc/passwd"))
    check("dirección desconocida", "No reconozco" in fails("connect_data_service", url=URL + "/nada"), fails("connect_data_service", url=URL + "/nada"))
    r = run("connect_data_service", url=URL + "/{z}/{x}/{y}.png")
    check("teselas XYZ", project.mapLayersByName(r["layers"][0])[0].isValid(), r)
    # ventana
    from owen.ui.finder_dialog import FinderDialog
    d = FinderDialog(q)
    d.topic.setCurrentIndex(d.topic.findData("luz"))
    check("ventana: fuentes del tema", d.table.rowCount() >= 1 and d.get.isEnabled(), d.table.rowCount())
    d.zone.setEditText(Z)
    n = len(project.mapLayers())
    d.download()
    check("ventana: descarga", len(project.mapLayers()) == n + 1 and "brillo medio" in d.detail.toPlainText(), d.status.text())
    d.topic.setCurrentIndex(d.topic.findData("poblacion"))
    d.table.selectAll()
    check("ventana: compara lo elegido", "Antes de cruzarlas" in d.detail.toPlainText() and not d.get.isEnabled())
    d.year.setText("veinte")
    d.search()
    check("ventana: año mal escrito", "cuatro números" in d.status.text(), d.status.text())
    d.year.clear()
    d.zone.setEditText("99,99,99,99")
    d.search()
    check("ventana: zona imposible", "rectángulo" in d.status.text(), d.status.text())
    d.url.setText(URL + "/wms")
    d.inspect()
    check("ventana: capas del servicio", d.layers.count() == 2, d.status.text())
    d.layers.setCurrentRow(0)
    d.add_layer()
    check("ventana: añade la capa", project.mapLayersByName("Ríos principales"), d.status.text())
    d.url.setText(URL + "/ckan/dataset")
    d.inspect()
    d.search_text.setText("hospitales")
    d.inspect()
    check("ventana: portal de datos", d.layers.count() == 1, d.status.text())
except Exception:  # noqa: BLE001
    traceback.print_exc()
    bad += 1
print("RESULTADO %d / %d" % (good, good + bad), flush=True)
server.shutdown()
project.clear()
sys.stdout.flush()
os._exit(bool(bad))
