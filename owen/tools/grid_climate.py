"""Lectura puntual de normales de WorldClim y lluvia mensual de CHIRPS."""
import csv
import datetime
import math
import os
from pathlib import Path
from tempfile import NamedTemporaryFile, mkdtemp
import urllib.request
import zipfile

from .registry import Param, ToolError

WORLD = "https://geodata.ucdavis.edu/climate/worldclim/2_1/base/"
RAIN = "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/global/cogs/"

PARAMS = [
    Param("point", "array", "coordenadas [longitud, latitud] en WGS 84", required=False),
    Param("source", "string", "worldclim para una celda de la malla global", required=False, enum=["worldclim"]),
    Param("rain_year", "integer", "año de CHIRPS para comparar lluvia mensual", required=False),
]


def location(qtools, point, area):
    if area and not point:
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsProject
        layer = qtools.resolve_layer(area)
        if not hasattr(layer, "getFeatures"):
            raise ToolError("Usa una capa de polígonos.")
        rows = layer.getSelectedFeatures() if layer.selectedFeatureCount() else layer.getFeatures()
        geom = QgsGeometry.unaryUnion([f.geometry() for f in rows if f.hasGeometry()])
        if geom.isEmpty() or not geom.area():
            raise ToolError("Selecciona un polígono con superficie.")
        xy = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"),
                                    QgsProject.instance()).transform(geom.pointOnSurface().asPoint())
        return xy.x(), xy.y()
    if area or not point or len(point) != 2:
        raise ToolError("Indica solo un polígono o un punto [longitud, latitud].")
    try:
        lon, lat = map(float, point)
    except (TypeError, ValueError):
        raise ToolError("Usa dos coordenadas numéricas.")
    if not -180 <= lon < 180 or not -90 < lat < 90:
        raise ToolError("Revisa la longitud y latitud.")
    return lon, lat


def _archive(folder, key):
    name = "wc2.1_10m_"+key
    path = folder/(name+".zip")
    expected = [name+"_%02d.tif" % m for m in range(1, 13)]
    if not path.exists():
        tmp = None
        try:
            with urllib.request.urlopen(WORLD+path.name, timeout=60) as resp:  # nosec B310 - origen y nombres fijos
                with NamedTemporaryFile(dir=str(folder), delete=False) as f:
                    tmp = Path(f.name)
                    while True:
                        block = resp.read(512*1024)
                        if not block:
                            break
                        f.write(block)
                        if f.tell() > 64*1024**2:
                            raise ToolError("El archivo supera el tamaño esperado.")
            with zipfile.ZipFile(tmp) as z:
                if not all(x in z.namelist() and z.getinfo(x).file_size < 64*1024**2 for x in expected):
                    raise ToolError("La descarga no contiene las doce normales mensuales.")
            os.replace(str(tmp), str(path))
            tmp = None
        finally:
            if tmp and tmp.exists():
                tmp.unlink()
    return ["/vsizip/"+path.as_posix()+"/"+s for s in expected]


def _pixel(path, lon, lat):
    from osgeo import gdal
    ds = gdal.Open(path)
    if ds is None:
        raise ToolError("No se pudo abrir la malla climatológica.")
    px, py = gdal.ApplyGeoTransform(gdal.InvGeoTransform(ds.GetGeoTransform()), lon, lat)
    if not (0 <= px < ds.RasterXSize and 0 <= py < ds.RasterYSize):
        raise ToolError("Punto fuera de la malla.")
    b = ds.GetRasterBand(1)
    v = float(b.ReadAsArray(int(px), int(py), 1, 1)[0, 0])
    if v == b.GetNoDataValue() or not math.isfinite(v) or v <= -9000:
        raise ToolError("La celda seleccionada no tiene datos. Elige otro punto terrestre.")
    return v * (b.GetScale() or 1) + (b.GetOffset() or 0)


def sample(folder, lon, lat, year=None):
    if year is not None and not 1981 <= year < datetime.date.today().year:
        raise ToolError("Elige un año completo de CHIRPS desde 1981.")
    folder.mkdir(parents=True, exist_ok=True)
    t, p = [[_pixel(path, lon, lat) for path in _archive(folder, key)] for key in ("tavg", "prec")]
    rain = None
    if year is not None:
        rain = [_pixel("/vsicurl?empty_dir=yes&timeout=30&url="+RAIN+"chirps-v3.0.%d.%02d.cog" % (year, i),
                       lon, lat) for i in range(1, 13)]
    if not all(-95 < x < 65 for x in t) or min(p) < 0 or (rain and min(rain) < 0):
        raise ToolError("Revisa la escala y las unidades de las mallas.")
    return t, p, rain


def report(qtools, root, point, area, year, draw=None, style="gaussen"):
    from ..core import climate
    from .source_tools import _in_thread
    lon, lat = location(qtools, point, area)
    folder = Path(root)/"WorldClim_2_1"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        t, p, rain = _in_thread(lambda: sample(folder, lon, lat, year))
    except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
        raise ToolError("No pude leer las mallas de clima. %s" % str(exc)[:140])
    data = dict(tmed={"normal": t}, precip={"normal": p}, period="1970–2000",
                station=dict(nombre="WorldClim 2.1", lon=lon, lat=lat), credit="WorldClim 2.1 · malla 10′")
    # El clasificador de Owen define el verano en el hemisferio norte. Se invierten las estaciones en el sur.
    series = data
    if lat < 0:
        series = dict(data, tmed={"normal": t[6:]+t[:6]}, precip={"normal": p[6:]+p[:6]})
    classification = climate.classify(series)
    out = Path(mkdtemp(dir=str(folder), prefix="consulta_"))
    table = out/"mensual.csv"
    with table.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["mes", "WorldClim_C", "WorldClim_mm"] + (["CHIRPS_v3_%d_mm" % year] if rain else []))
        for i in range(12):
            writer.writerow([i+1, round(t[i], 2), round(p[i], 2)] + ([round(rain[i], 2)] if rain else []))
    msg = ("WorldClim 2.1, 1970–2000 · celda de malla de 10′ en %.5f, %.5f. Sin estación local. "
           "Media %.1f °C y %.1f mm/año. Köppen-García orientativo %s. " % (
               lon, lat, sum(t)/12, sum(p), classification["formula"]))
    if area:
        msg += "Usé un punto interior del área. "
    if lat < 0:
        msg += "Desplacé seis meses para el cálculo estacional del hemisferio sur. "
    if rain:
        msg += "CHIRPS v3 de %s sumó %.1f mm. Esa serie anual se compara por separado en el CSV. " % (year, sum(rain))
    target = table
    if draw:
        target = out/"climograma.png"
        draw(data, classification, str(target), style)
    (out/"LEEME.txt").write_text(msg+"\nhttps://worldclim.org/data/worldclim21.html\n"+
                                 ("https://chc.ucsb.edu/data/chirps3\n" if rain else ""), encoding="utf-8")
    return {"message": msg+"Resultados en "+str(out), "path": str(target), "csv": str(table),
            "formula": classification["formula"]}
