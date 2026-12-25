"""Dibujo de los mapas artísticos de `design_map` (2.74.0): consigue el terreno, dibuja con `core/map_art.py` y pone el
resultado en el mapa del layout. Las capas del proyecto no cambian.

El dibujo es una imagen con coordenadas, a la medida exacta de la hoja, guardada en `<descargas>/Mapas_artisticos/<nombre>`.
Se coloca encima de lo que representa: lo de abajo queda tapado pero sigue dando su leyenda y sus nombres. Si después se
cambia la vista o la hoja, `edit_layout_page` vuelve a dibujarlo.
"""
import math
import os
import re

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFillSymbol,
    QgsLineSymbol,
    QgsMapLayerStyle,
    QgsProject,
    QgsRasterLayer,
    QgsRectangle,
    QgsSingleSymbolRenderer,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QPointF, Qt
from qgis.PyQt.QtGui import QColor, QImage, QPainter, QPen, QPolygonF

from ..core import map_style as S
from ..core.i18n import tr
from ..simbologia.compat import symbol_of
from . import map_effects as FX
from .normed_layout_tools import INSET_TAG
from .registry import ToolError

FOLDER = "Mapas_artisticos"
TERRAIN = "Terreno_mundial"
TILES = "https://s3.amazonaws.com/elevation-tiles-prod/geotiff/%d/%d/%d.tif"
CREDIT = "Terreno: Terrain Tiles (SRTM, GMTED2010, ETOPO1, INEGI)"
DENSITY = 10.0              # pixeles por milímetro (254 ppp)
MAX_SIDE = 3400
MARGIN = 0.04
EARTH = 6371000.0


def _hint(kind, name):
    group = getattr(QPainter, "RenderHint", QPainter)
    return getattr(group, name) if kind == "hint" else None


def _format(name):
    return getattr(QImage, "Format_" + name, None) or getattr(QImage.Format, "Format_" + name)


def _cap(name):
    return getattr(Qt, name, None) or getattr(Qt.PenCapStyle, name)


def _to_array(image):
    """QImage → matriz de 0 a 1 (rojo, verde, azul, transparencia)."""
    import numpy as np
    image = image.convertToFormat(_format("RGBA8888"))
    bits = image.constBits()
    bits.setsize(image.sizeInBytes())
    a = np.frombuffer(bits, "uint8").reshape(image.height(), image.bytesPerLine() // 4, 4)[:, :image.width()]
    return a.astype("float32") / 255.0


def _to_image(a):
    from ..core import map_art as A
    data = A.to_bytes(a)
    h, w = data.shape[:2]
    return QImage(data.tobytes(), w, h, w * 4, _format("RGBA8888")).copy()


# ------------------------------------------------------------------------------------------------- terreno
def _fetch_tile(url, path):
    """Baja un cuadro a la carpeta si no estaba. True si existe."""
    import urllib.error
    import urllib.request
    if os.path.exists(path):
        return os.path.getsize(path) > 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    last = None
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "QGIS"})
            with urllib.request.urlopen(req, timeout=40) as resp:  # nosec B310 - dirección https fija
                data = resp.read()
            part = "%s.%d.part" % (path, os.getpid())
            with open(part, "wb") as fh:
                fh.write(data)
            os.replace(part, path)
            return True
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 404):
                return False
            last = exc
        except OSError as exc:
            last = exc
    raise last


def _tiles(wkt, bounds, cell_m, folder):
    """Cuadros del terreno mundial que tocan el rectángulo, con el detalle que pide la hoja."""
    from osgeo import osr
    here, web = osr.SpatialReference(), osr.SpatialReference()
    here.ImportFromWkt(wkt)
    web.ImportFromEPSG(4326)
    for s in (here, web):
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    osr.UseExceptions()
    t = osr.CoordinateTransformation(here, web)
    x0, y0, x1, y1 = bounds
    spots = []
    n = 72
    for i in range(n + 1):
        for j in range(n + 1):
            try:
                lon, lat, _z = t.TransformPoint(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * j / n)
            except RuntimeError:
                continue
            if math.isfinite(lon) and math.isfinite(lat) and abs(lat) < 85.05:
                spots.append((lon, lat))
    if not spots:
        return []
    middle = sorted(abs(p[1]) for p in spots)[len(spots) // 2]
    zoom = math.ceil(math.log2(40075016.0 * math.cos(math.radians(middle)) / (512 * cell_m * 1.25)))
    zoom = max(0, min(14, zoom))
    while True:
        size = 2 ** zoom
        found = set()
        for lon, lat in spots:
            x = int((lon + 180.0) / 360.0 * size) % size
            y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * size)
            found.add((zoom, x, min(max(y, 0), size - 1)))
        if len(found) <= 110 or zoom == 0:
            break
        zoom -= 1
    return [(TILES % f, os.path.join(folder, str(f[0]), str(f[1]), "%d.tif" % f[2])) for f in sorted(found)]


def _read_terrain(wkt, bounds, shape, source, cell_m, folder, progress, stop):
    """Alturas (metros) del rectángulo, de un archivo o del terreno mundial. NaN donde no hay. Corre en otro hilo."""
    import numpy as np
    from concurrent.futures import ThreadPoolExecutor
    from osgeo import gdal
    if source is None:
        wanted = _tiles(wkt, bounds, cell_m, folder)
        done, files = 0, []
        with ThreadPoolExecutor(8) as pool:
            for (url, path), ok in zip(wanted, pool.map(lambda w: _fetch_tile(*w) if not stop() else False, wanted)):
                done += 1
                progress(5 + 60.0 * done / len(wanted), tr("Bajo el terreno…"))
                if ok:
                    files.append(path)
        if stop():
            from . import background
            raise background.Cancelled()
    else:
        files = [source]
    if not files:
        raise ToolError("No hay terreno en esta zona.")
    ds = gdal.Warp("", files, format="MEM", dstSRS=wkt, outputBounds=bounds, width=shape[1], height=shape[0],
                   resampleAlg="cubicspline" if source is None else "bilinear", dstNodata=-32768, outputType=gdal.GDT_Float32,
                   multithread=True)
    if ds is None:
        raise ToolError("No pude leer el terreno de la zona.")
    z = ds.GetRasterBand(1).ReadAsArray().astype("float32")
    z[(z <= -12500) | (z > 9200) | ~np.isfinite(z)] = np.nan
    if not np.isfinite(z).any():
        raise ToolError("El modelo de elevación no tiene datos en esta zona.")
    return z


# ------------------------------------------------------------------------------------------------- dibujo
class Canvas:
    """La hoja donde se dibuja: tamaño en pixeles, extensión con un margen y carpeta de los archivos."""

    def __init__(self, mp, rect, name, low=False):
        self.crs = mp.crs()
        ext = QgsRectangle(mp.extent())
        self.mm = min(DENSITY * (.6 if low else 1), MAX_SIDE / max(rect[2], rect[3]))
        self.cell = ext.width() / (rect[2] * self.mm)
        pad = int(MARGIN * max(rect[2], rect[3]) * self.mm)
        self.w, self.h = int(round(rect[2] * self.mm)) + 2 * pad, int(round(rect[3] * self.mm)) + 2 * pad
        cx, cy = ext.center().x(), ext.center().y()
        self.x0, self.y1 = cx - self.w * self.cell / 2.0, cy + self.h * self.cell / 2.0
        self.x1, self.y0 = self.x0 + self.w * self.cell, self.y1 - self.h * self.cell
        try:
            from qgis.core import QgsUnitTypes
            factor = QgsUnitTypes.fromUnitToUnitFactor(self.crs.mapUnits(), QgsCoordinateReferenceSystem("EPSG:3857").mapUnits())
        except Exception:  # noqa: BLE001
            factor = 1.0
        self.cell_m = self.cell * factor
        from ..core import settings
        # sin preguntar: resaltar un lugar no debe abrir la ventana de «¿dónde guardo?»
        self.root = settings.download_dir() or os.path.join(settings.data_dir(), "mapas")
        base = os.path.join(self.root, FOLDER)
        slug = re.sub(r"[^\w\-]+", "_", S.normalize(name)).strip("_")[:50] or "mapa"
        self.folder, i = os.path.join(base, slug), 2
        while True:                         # dos ventanas de QGIS pueden dibujar a la vez
            try:
                os.makedirs(self.folder)
                break
            except FileExistsError:
                self.folder, i = os.path.join(base, "%s_%d" % (slug, i)), i + 1
        self.count = 0

    @property
    def shape(self):
        return self.h, self.w

    @property
    def rect(self):
        return QgsRectangle(self.x0, self.y0, self.x1, self.y1)

    @property
    def bounds(self):
        return self.x0, self.y0, self.x1, self.y1

    def wkt(self):
        try:
            from qgis.core import Qgis
            return self.crs.toWkt(Qgis.CrsWktVariant.Preferred)
        except (ImportError, AttributeError):
            return self.crs.toWkt(QgsCoordinateReferenceSystem.WKT_PREFERRED)

    def render(self, layers, overrides, background=None):
        """Dibuja capas de QGIS (sin letreros) en una matriz de color."""
        from qgis.core import QgsMapRendererCustomPainterJob, QgsMapSettings
        from qgis.PyQt.QtCore import QSize
        image = QImage(self.w, self.h, _format("ARGB32_Premultiplied"))
        image.fill(QColor(background) if background else QColor(0, 0, 0, 0))
        ms = QgsMapSettings()
        ms.setLayers(layers)
        ms.setLayerStyleOverrides({k: v for k, v in overrides.items() if any(ly.id() == k for ly in layers)})
        ms.setDestinationCrs(self.crs)
        ms.setOutputSize(QSize(self.w, self.h))
        ms.setOutputDpi(self.mm * 25.4)
        ms.setExtent(self.rect)
        ms.setTransformContext(QgsProject.instance().transformContext())
        ms.setEllipsoid(QgsProject.instance().ellipsoid())
        ms.setBackgroundColor(QColor(0, 0, 0, 0))
        for name, on in (("DrawLabeling", False), ("Antialiasing", True), ("UseAdvancedEffects", True)):
            try:
                from qgis.core import Qgis
                flag = getattr(Qgis.MapSettingsFlag, name)
            except (ImportError, AttributeError):
                flag = getattr(QgsMapSettings, name)
            ms.setFlag(flag, on)
        p = QPainter(image)
        try:
            job = QgsMapRendererCustomPainterJob(ms, p)
            job.renderSynchronously()
        finally:
            p.end()
        return _to_array(image)

    def save(self, a, name):
        """Guarda la imagen con sus coordenadas y devuelve una capa privada."""
        from osgeo import gdal
        from ..core import map_art as A
        data = A.to_bytes(a)
        self.count += 1
        path = os.path.join(self.folder, "dibujo_%d.tif" % self.count)
        solid = bool((data[..., 3] == 255).all())
        bands = 3 if solid else 4
        ds = gdal.GetDriverByName("GTiff").Create(path, self.w, self.h, bands, gdal.GDT_Byte, [
            "COMPRESS=DEFLATE", "PREDICTOR=2", "TILED=YES", "PHOTOMETRIC=RGB"] + ([] if solid else ["ALPHA=YES"]))
        ds.SetGeoTransform((self.x0, self.cell, 0, self.y1, 0, -self.cell))
        ds.SetProjection(self.wkt())
        for i in range(bands):
            ds.GetRasterBand(i + 1).WriteArray(data[..., i])
        ds.BuildOverviews("AVERAGE", [2, 4])
        ds = None
        return self.layer(path, name)

    def save_terrain(self, z):
        """El terreno recortado, para la leyenda de alturas y para subir los letreros en la vista oblicua."""
        import numpy as np
        from osgeo import gdal
        path = os.path.join(self.folder, "terreno.tif")
        a = z[::3, ::3]
        ds = gdal.GetDriverByName("GTiff").Create(path, a.shape[1], a.shape[0], 1, gdal.GDT_Float32, ["COMPRESS=DEFLATE", "TILED=YES"])
        ds.SetGeoTransform((self.x0, self.cell * 3, 0, self.y1, 0, -self.cell * 3))
        ds.SetProjection(self.wkt())
        ds.GetRasterBand(1).SetNoDataValue(-32768)
        ds.GetRasterBand(1).WriteArray(np.where(np.isfinite(a), a, -32768))
        ds = None
        return self.layer(path, tr("Altitud"))

    def layer(self, path, name):
        lyr = QgsRasterLayer(path, name, "gdal")
        if not lyr.isValid():
            raise ToolError("No pude guardar el dibujo del mapa en %s." % self.folder)
        lyr.setCrs(self.crs)
        lyr.setCustomProperty(INSET_TAG, True)
        try:
            from qgis.core import QgsBilinearRasterResampler
            lyr.resampleFilter().setZoomedInResampler(QgsBilinearRasterResampler())
            lyr.resampleFilter().setZoomedOutResampler(QgsBilinearRasterResampler())
        except AttributeError:
            pass
        return lyr


def is_terrain(lyr):
    """¿Es un ráster de alturas en metros guardado en el equipo?"""
    from .scene3d_tools import _DERIVED, _is_raster
    name = S.normalize(lyr.name()).replace("_", " ")
    return isinstance(lyr, QgsRasterLayer) and _is_raster(lyr) and lyr.bandCount() == 1 and S.is_elevation(lyr.name()) and \
        not _DERIVED.search(name)


def hollow(st, k, role=None):
    """Polígono sin relleno, para que se vea el dibujo de abajo."""
    if st.get("art") == "fantasia":
        return QgsFillSymbol.createSimple({"style": "no", "outline_color": st["accent"], "outline_width": "%g" % (.32 * k),
                                           "outline_style": "dash", "joinstyle": "round"})
    return QgsFillSymbol.createSimple({"style": "no", "outline_color": FX._rgba(st["border"], 190),
                                       "outline_width": "%g" % ((.4 if role == "limit" else .22) * k), "joinstyle": "round"})


def by_hand(symbol, k, polygon=False):
    """Convierte el trazo en dos pasadas temblorosas, como a mano."""
    from qgis.core import Qgis, QgsGeometryGeneratorSymbolLayer
    if symbol.symbolLayerCount() != 1:
        return symbol
    base = symbol.symbolLayer(0)
    color = base.strokeColor() if polygon else base.color()
    width = base.strokeWidth() if polygon else base.width()
    out = None
    for seed, w, alpha in ((7, .85, 235), (23, .55, 150)):
        c = QColor(color)
        c.setAlpha(alpha)
        line = QgsLineSymbol.createSimple({"color": "%d,%d,%d,%d" % (c.red(), c.green(), c.blue(), alpha), "width": "%g" % (width * w),
                                           "capstyle": "round", "joinstyle": "round"})
        shape = "boundary($geometry)" if polygon else "$geometry"
        gen = QgsGeometryGeneratorSymbolLayer.create({
            "geometryModifier": "coalesce(wave_randomized(%s, %g, %g, %g, %g, %d), %s)" % (shape, 5 * k, 16 * k, .05 * k, .3 * k, seed, shape)})
        kinds = getattr(Qgis, "SymbolType", None)
        gen.setSymbolType(kinds.Line if kinds else 1)
        gen.setUnits(FX.render_mm())
        gen.setSubSymbol(line)
        if out is None:
            out = symbol_of(QgsFillSymbol, [gen]) if polygon else symbol_of(QgsLineSymbol, [gen])
        else:
            out.appendSymbolLayer(gen)
    return out


def lift(expression, terrain, factor):
    """Expresión que sube un punto según la altura del terreno (vista oblicua)."""
    crs = terrain.crs()
    here = crs.authid() or "WKT:" + crs.toWkt()
    here = here.replace("'", "''")
    return ("with_variable('p', transform(%s, @layer_crs, '%s'), transform(translate(@p, 0, coalesce(raster_value('%s', 1, @p), 0) * %.10g), "
            "'%s', @layer_crs))" % (expression, here, terrain.id(), factor, here))


def _strokes(cv, paper, draw):
    """Pinta con QPainter sobre una matriz de color y la devuelve."""
    import numpy as np
    image = _to_image(np.dstack([paper, np.ones(paper.shape[:2], "float32")])).convertToFormat(_format("ARGB32_Premultiplied"))
    p = QPainter(image)
    p.setRenderHint(_hint("hint", "Antialiasing"), True)
    try:
        draw(p)
    finally:
        p.end()
    return _to_array(image)[..., :3]


def _pen(color, width, alpha=255):
    c = QColor(color)
    c.setAlpha(alpha)
    pen = QPen(c, max(width, .35))
    pen.setCapStyle(_cap("RoundCap"))
    pen.setJoinStyle(getattr(Qt, "RoundJoin", None) or Qt.PenJoinStyle.RoundJoin)
    return pen


def _poly(points):
    return QPolygonF([QPointF(float(x), float(y)) for x, y in points])


def _distance(mask):
    """Distancia en pixeles hasta lo más cercano que esté en la máscara."""
    from osgeo import gdal
    h, w = mask.shape
    drv = gdal.GetDriverByName("MEM")
    a, b = drv.Create("", w, h, 1, gdal.GDT_Byte), drv.Create("", w, h, 1, gdal.GDT_Float32)
    a.GetRasterBand(1).WriteArray(mask.astype("uint8"))
    gdal.ComputeProximity(a.GetRasterBand(1), b.GetRasterBand(1), ["VALUES=1", "DISTUNITS=PIXEL"])
    return b.GetRasterBand(1).ReadAsArray()


def _waterlines(img, sea, mm, ink, gaps=(1.0, 2.2, 3.7, 5.6)):
    """Costa a tinta y líneas de agua cada vez más separadas."""
    import numpy as np
    from ..core import map_art as A
    if not sea.any() or sea.all():
        return img
    smooth = A.blur(sea.astype("float32"), .35 * mm)
    d = _distance(smooth < .5)
    for i, g in enumerate(gaps):
        a = np.clip(.05 * mm - np.abs(d - g * mm) + .5, 0, 1) * (.75 - .15 * i)
        img = A.mix(img, A.rgb(ink), a)
    g = np.maximum(np.hypot(*np.gradient(smooth)), 1e-4)
    return A.mix(img, A.rgb(ink), np.clip(.13 * mm - np.abs(smooth - .5) / g + .5, 0, 1) * .95)


def _paper(cv, color, seed=11):
    import numpy as np
    from ..core import map_art as A
    base = np.broadcast_to(A.rgb(color), cv.shape + (3,))
    return base * (.97 + .06 * (A.paper_grain(cv.shape, cv.mm, seed) - .5))[..., None]


def ink_drawing(cv, z, ok, st):
    """Plumilla: trazos que bajan por las laderas, puntos en las sombras y líneas de agua."""
    from ..core import map_art as A
    mm = cv.mm
    sea = A.sea_mask(z, ok)
    img = _paper(cv, st["map"])
    img = A.mix(img, img * A.rgb("#E3E6DF"), sea.astype("float32"))
    img = _waterlines(img, sea, mm, st["ink"])
    lines, dots = A.hachures(z, ok, cv.cell_m, mm), A.stipple(z, ok, cv.cell_m, mm)

    def draw(p):
        groups = {}
        for pts, w in lines:
            groups.setdefault(round(w / mm / .03), []).append(pts)
        for g, items in sorted(groups.items()):
            p.setPen(_pen(st["ink"], g * .03 * mm, 232))
            for pts in items:
                p.drawPolyline(_poly(pts))
        p.setPen(_pen(st["ink"], .16 * mm, 200))
        if dots:
            p.drawPoints(_poly([(x, y) for x, y, _r in dots]))
    return _strokes(cv, img, draw)


def fantasy_drawing(cv, z, ok, st, woods=None):
    """Mapa de novela: montañas dibujadas donde de verdad las hay, bosques de arbolitos y costa con líneas de agua."""
    import numpy as np
    from ..core import map_art as A
    mm = cv.mm
    sea = A.sea_mask(z, ok)
    img = _paper(cv, st["map"])
    img = img * (.93 + .14 * (A.noise(cv.shape, 45 * mm, 5, 4) - .5))[..., None]
    if sea.any() and not sea.all():
        near = np.clip(1 - _distance(sea) / (3.2 * mm), 0, 1) * ~sea
        img = A.mix(img, img * A.rgb("#C9A66B"), near ** 1.5 * .55)
        img = A.mix(img, A.rgb(st["water"]) * img / A.rgb(st["map"]), sea.astype("float32"))
    img = _waterlines(img, sea, mm, st["ink"])
    hills = A.peaks(z, ok, cv.cell_m, mm)
    rng = np.random.default_rng(9)
    ink, light, dark = st["ink"], QColor(st["map"]).lighter(104), QColor(st["relief"][2])
    things = [(y, "p", (x, y, t, kind)) for x, y, t, kind in hills]
    if woods is not None and woods.any():
        s = 2.1 * mm
        blocked = np.zeros(cv.shape, bool)
        for x, y, t, _kind in hills:
            blocked[int(max(y - t, 0)):int(y) + 1, int(max(x - .6 * t, 0)):int(x + .6 * t) + 1] = True
        for r in np.arange(s, cv.h, s * .8):
            for c in np.arange(s, cv.w, s):
                x, y = c + rng.uniform(-.45, .45) * s, r + rng.uniform(-.35, .35) * s
                i, j = int(min(max(y, 0), cv.h - 1)), int(min(max(x, 0), cv.w - 1))
                if woods[i, j] and not blocked[i, j] and not sea[i, j]:
                    things.append((y, "t", (x, y, rng.uniform(.8, 1.15) * 2.3 * mm)))
    things.sort(key=lambda q: q[0])
    none = getattr(Qt, "NoPen", None) or Qt.PenStyle.NoPen

    def mountain(p, x, y, t):
        half = t * rng.uniform(.70, .92)
        top = (x + rng.uniform(-.08, .08) * t, y - t)

        def side(end, bumps=6):
            pts = [top]
            for i in range(1, bumps):
                f = i / float(bumps)
                fx, fy = top[0] + (end[0] - top[0]) * f ** 1.12, top[1] + (end[1] - top[1]) * f ** .92
                pts.append((fx + rng.uniform(-.035, .035) * t, fy + rng.uniform(-.03, .03) * t))
            return pts + [end]
        left, right = side((x - half, y)), side((x + half, y + .02 * t))
        ridge = [top]
        for i in range(1, 5):                               # el filo baja quebrado y separa la luz de la sombra
            ridge.append((top[0] + (.10 + .06 * (-1) ** i) * t * i / 2.2, top[1] + t * .19 * i))
        p.setPen(none)
        p.setBrush(light)
        p.drawPolygon(_poly(left[::-1] + right[1:]))
        p.setBrush(dark)
        p.drawPolygon(_poly(ridge + right[::-1]))
        p.setBrush(getattr(Qt, "NoBrush", None) or Qt.BrushStyle.NoBrush)
        p.setPen(_pen(ink, .10 * mm, 215))
        n = max(int(t / (.62 * mm)), 3)
        for i in range(1, n):                               # rayado de la sombra, paralelo a la ladera
            f = i / float(n)
            sx, sy = top[0] + (right[-1][0] - top[0]) * f ** 1.1, top[1] + (y - top[1]) * f ** .94
            long = t * (.14 + .22 * f) * rng.uniform(.75, 1.1)
            p.drawLine(QPointF(sx - .03 * t, sy), QPointF(sx - .03 * t - long * .30, min(sy + long, y)))
        p.setPen(_pen(ink, .13 * mm, 200))
        p.drawPolyline(_poly(ridge[:4]))
        p.setPen(_pen(ink, .20 * mm))
        p.drawPolyline(_poly(left))
        p.setPen(_pen(ink, .28 * mm))
        p.drawPolyline(_poly(right))

    def hill(p, x, y, t):
        w = t * 1.0
        pts = [(x - w + 2 * w * i / 12.0, y - math.sin(math.pi * i / 12.0) ** .8 * t * .72) for i in range(13)]
        p.setPen(none)
        p.setBrush(light)
        p.drawPolygon(_poly(pts))
        p.setPen(_pen(ink, .17 * mm))
        p.setBrush(getattr(Qt, "NoBrush", None) or Qt.BrushStyle.NoBrush)
        p.drawPolyline(_poly(pts))
        p.setPen(_pen(ink, .09 * mm, 200))
        for i in range(8, 12):
            a, b = pts[i]
            p.drawLine(QPointF(a - .08 * t, b + .10 * t), QPointF(a - .18 * t, min(b + .34 * t, y)))

    def tree(p, x, y, t):
        p.setPen(_pen(ink, .13 * mm))
        p.drawLine(QPointF(x, y), QPointF(x, y - .35 * t))
        p.setBrush(QColor("#A9A66A"))
        p.drawEllipse(QPointF(x, y - .66 * t), .33 * t, .38 * t)
        p.setPen(_pen(ink, .09 * mm, 190))
        p.drawLine(QPointF(x + .14 * t, y - .82 * t), QPointF(x + .20 * t, y - .5 * t))

    def draw(p):
        for _y, kind, d in things:
            if kind == "t":
                tree(p, *d)
            elif d[3] == "monte":
                mountain(p, *d[:3])
            else:
                hill(p, *d[:3])
    return _strokes(cv, img, draw), len(hills)


def ridge_drawing(cv, z, ok, st):
    """Perfiles apilados: cada línea es un corte del terreno de oeste a este."""
    import numpy as np
    from ..core import map_art as A
    img = np.broadcast_to(A.rgb(st["map"]), cv.shape + (3,)).copy()
    try:
        rows = A.ridgelines(z, ok & (z > 0) if (z > 0).any() else ok, cv.cell_m, cv.mm)
    except ValueError:
        raise ToolError("El terreno de la zona es plano: las crestas no se verían. Prueba con una zona de montaña.")
    skip = max(int(cv.mm * .18), 1)
    none = getattr(Qt, "NoPen", None) or Qt.PenStyle.NoPen

    def draw(p):
        for base, up in rows:
            run = []
            for c in list(range(0, cv.w, skip)) + [None]:
                if c is not None and np.isfinite(up[c]):
                    run.append((c, base - up[c]))
                    continue
                if len(run) > 2:
                    p.setPen(none)
                    p.setBrush(QColor(st["map"]))
                    p.drawPolygon(_poly([(run[0][0], base + 1)] + run + [(run[-1][0], base + 1)]))
                    p.setPen(_pen(st["ink"], .2 * cv.mm))
                    p.setBrush(getattr(Qt, "NoBrush", None) or Qt.BrushStyle.NoBrush)
                    p.drawPolyline(_poly(run))
                run = []
    return _strokes(cv, img, draw)


# ------------------------------------------------------------------------------------------------- composición
class Result:
    def __init__(self):
        self.credits, self.notes, self.hidden, self.terrain, self.factor = [], [], [], None, 0.0


def _area(ly):
    """¿La capa cubre superficie (ráster o polígono con relleno)?"""
    if not isinstance(ly, QgsVectorLayer):
        return True
    return ly.geometryType() == QgsWkbTypes.PolygonGeometry and S.role_of(ly.name()) != "limit"


def compose(qtools, cv, stack, overrides, visible, context, st, key, k, add, oblique=False, planet=False):
    """Dibuja el estilo artístico. `stack` va de arriba a abajo; `add` registra las capas privadas nuevas.
    → (pila nueva, Result). Los nombres y la leyenda siguen saliendo de las capas de abajo."""
    import numpy as np
    from ..core import map_art as A
    from . import background
    from . import rkit
    out = Result()
    art = st.get("art")
    own = next((ly for ly in visible if is_terrain(ly)), None)
    others = [ly for ly in stack if ly not in context]
    areas = [ly for ly in others if _area(ly)]
    need = art in S.RELIEF or (art in S.FILTERS and not areas and not context)
    z = None
    if need:
        source = None
        if own is None or art == "marino":
            from .scene3d_tools import _own_dem
            own = own or _own_dem(QgsRectangle(cv.rect), cv.crs)
        if own is not None:
            box = QgsCoordinateTransform(own.crs(), cv.crs, QgsProject.instance()).transformBoundingBox(own.extent())
            if box.intersects(cv.rect) and box.width() / max(own.width(), 1) < cv.cell * 40:
                source = rkit.source_path(own)
        wkt, bounds, shape, cell_m = cv.wkt(), cv.bounds, cv.shape, cv.cell_m
        folder = os.path.join(cv.root, TERRAIN)
        z = background.run_function(lambda progress, stop: _read_terrain(wkt, bounds, shape, source, cell_m, folder, progress, stop),
                                    tr("Preparo el terreno…"))
        if source is None:
            out.credits.append(CREDIT)
    mm = cv.mm

    def filled():
        full, ok = A.fill_gaps(z)
        return full, ok

    if art in S.RELIEF:
        woods = [ly for ly in visible if isinstance(ly, QgsVectorLayer) and S.role_of(ly.name()) == "green" and
                 ly.geometryType() == QgsWkbTypes.PolygonGeometry]
        mask = cv.render(woods, {})[..., 3] > .3 if art == "fantasia" and woods else None
        colors = st["relief"]

        def work(_progress=None, _stop=None):
            full, ok = filled()
            if art == "dramatico":
                return A.dramatic(full, ok, cv.cell_m, mm, colors), ok, None
            if art == "cartel":
                return A.poster(full, ok, cv.cell_m, mm, colors, st["water"])[0], ok, None
            if art == "iluminado":
                img, step = A.illuminated(full, ok, cv.cell_m, mm, colors)
                return img, ok, step
            if art == "marino":
                return A.seafloor(full, ok, cv.cell_m, mm, colors), ok, None
            return None, ok, None
        try:
            img, ok, step = background.run_function(work, tr("Dibujo el relieve…"))
        except ValueError:
            raise ToolError("En esta zona no hay mar con fondo: aleja la vista hacia la costa o elige otro estilo.")
        full = np.nan_to_num(z, nan=0.0)
        if img is None:
            full = A.fill_gaps(z)[0]
            if art == "plumilla":
                img = ink_drawing(cv, full, ok, st)
            elif art == "fantasia":
                img, count = fantasy_drawing(cv, full, ok, st, mask)
                out.hidden += [ly for ly in woods]
                if not count:
                    out.notes.append(tr("La zona es muy plana: casi no hay montañas que dibujar."))
            else:
                img = ridge_drawing(cv, full, ok, st)
        if step:
            out.notes.append(tr("Curvas cada %g m.") % step)
        alpha = A.blur(ok.astype("float32"), .6) if not ok.all() else np.ones(cv.shape, "float32")
        drawn = add(cv.save(np.dstack([img, alpha]), "Dibujo - relieve"))
        rasters = [ly for ly in others if isinstance(ly, QgsRasterLayer)]
        floating = [ly for ly in others if ly not in rasters and ly not in out.hidden]
        lines = [ly for ly in context]
        flat = art in ("plumilla", "fantasia", "crestas")
        if not flat or oblique:
            out.terrain = add(cv.save_terrain(np.where(z <= 0, z, np.nan) if art == "marino" else np.where(z > 0, z, np.nan)))
        out.hidden += [ly for ly in rasters if is_terrain(ly)]
        below = [out.terrain] if out.terrain is not None else []
        if not oblique:
            return floating + lines + [drawn] + rasters + below, out
        # vista oblicua: todo se dibuja en plano y luego se levanta; los puntos y los letreros suben por su cuenta
        points = [ly for ly in floating if ly.geometryType() == QgsWkbTypes.PointGeometry]
        flatmap = cv.render([ly for ly in floating if ly not in points] + lines + [drawn], overrides, st["map"])[..., :3]
        ground = np.maximum(np.nan_to_num(z, nan=0.0), 0)
        span = float(np.percentile(ground, 99.8) - np.percentile(ground, 1))
        up = (min(10.0, .075 * cv.h / mm) * mm) / max(span, 1.0)
        low = float(np.percentile(ground, 1))
        raised = A.oblique(flatmap, A.blur(ground - low, .45 * mm), up)
        out.factor = up * cv.cell
        out.low = low
        top = add(cv.save(np.dstack([raised, np.ones(cv.shape, "float32")]), "Dibujo - oblicuo"))
        return points + [top] + [ly for ly in floating if ly not in points] + lines + [drawn] + rasters + below, out
    # ---- filtros: se dibuja lo que hay y se transforma
    index = next((i for i, ly in enumerate(others) if _area(ly)), len(others))
    floating, base = others[:index], others[index:] + list(context)
    if base:
        got = cv.render(base, overrides)
        img, alpha = got[..., :3], got[..., 3]
        img = np.where(alpha[..., None] > .02, img, A.rgb(st["map"]))
        if context and not planet:                          # mar alrededor
            img, alpha = A.mix(np.broadcast_to(A.rgb(st["water"]), img.shape), img, alpha), np.ones(cv.shape, "float32")
    else:
        full, ok = filled()
        sea = A.sea_mask(full, ok)
        img = A.ramp(A.levels(full, ok & ~sea), st["relief"])
        zs = A.blur(np.where(sea, 0, full), .5 * mm)
        img = img * (.62 + .5 * A.light(zs, cv.cell_m, 315, 45, A.exaggeration(zs, cv.cell_m, ok & ~sea, 28)))[..., None]
        img = np.where(sea[..., None], A.rgb(st["water"]), np.clip(img, 0, 1))
        alpha = ok.astype("float32")
    height = None
    if art == "bloques" and z is not None:
        height = np.maximum(np.nan_to_num(z, nan=0.0), 0)
        height = height / A.nice_interval(max(float(height.max()), 1.0), 9)

    def paint(_progress=None, _stop=None):
        if art == "acuarela":
            return A.watercolor(img, alpha, mm, st["map"])
        if art == "boceto":
            return A.pencil(img, alpha, mm, st["map"])
        return A.bricks(img, alpha, mm, 2.6 * k, height)
    done = background.run_function(paint, tr("Pinto el mapa…"))
    if done.shape[-1] == 3:
        done = np.dstack([done, np.ones(cv.shape, "float32")])
    drawn = add(cv.save(done, "Dibujo - %s" % key))
    return floating + [drawn] + base, out


def surroundings(cv, stack, overrides, veil, effect, background_color, dark, add):
    """Alrededor del lugar elegido: borroso o en gris. Devuelve la capa que reemplaza al velo."""
    import numpy as np
    from ..core import map_art as A
    img = cv.render(stack, overrides, background_color)[..., :3]
    mask = cv.render([veil], {})[..., 3]
    mask = np.clip(mask / max(float(mask.max()), 1e-6), 0, 1)
    if effect == "gris":
        img = A.duller(img, dark)
    else:
        img = A.mix(A.blur(img, 1.5 * cv.mm), A.rgb(background_color), .18)
    return add(cv.save(np.dstack([img, mask]), "Alrededor"))


def globe_shade(cv, radius, add, dark=False):
    """Luz y atmósfera del globo: brillo arriba a la izquierda, orilla oscura y un halo afuera."""
    import numpy as np
    from ..core import map_art as A
    x = cv.x0 + (np.arange(cv.w, dtype="float32") + .5) * cv.cell
    y = cv.y1 - (np.arange(cv.h, dtype="float32") + .5) * cv.cell
    x, y = x[None, :] / radius, y[:, None] / radius
    r = np.hypot(x, y)
    nz = np.sqrt(np.clip(1 - r * r, 0, 1))
    lit = np.clip((-.48 * x + .55 * y + .68 * nz), 0, 1)
    shine = np.clip((lit - .90) / .10, 0, 1) ** 2 * (.10 if dark else .30)
    night = np.clip(.72 - lit, 0, 1) * .85
    out = np.zeros(cv.shape + (4,), "float32")
    inside = r <= 1
    out[..., :3] = np.where((shine > night)[..., None], 1.0, A.rgb("#071426"))
    out[..., 3] = np.maximum(shine, night) * inside
    halo = np.exp(-np.clip(r - 1, 0, 9) / .035) * .75 * (.35 + .65 * np.clip(.5 + (-.55 * x + .6 * y), 0, 1))
    out[..., :3] = np.where(inside[..., None], out[..., :3], A.rgb("#8CC4EA"))
    out[..., 3] = np.where(inside, out[..., 3], halo)
    return add(cv.save(out, "Luz del globo"))


def _crs_name(crs):
    """Nombre del SRC para las expresiones de QGIS, también si es propio del mapa."""
    return (crs.authid() or "PROJ:" + crs.toProj()).replace("'", "''")


def words(clone, st, k, map_crs, denominator):
    """Mapa tipográfico: la línea o el polígono se dibuja con su propio nombre. False si la capa no tiene nombres."""
    from qgis.core import QgsNullSymbolRenderer, QgsPalLayerSettings, QgsProperty, QgsVectorLayerSimpleLabeling
    from .map_design_tools import _name_field, _placement, text_format
    field = _name_field(clone)
    if not field:
        return False
    role = S.role_of(clone.name())
    s = QgsPalLayerSettings()
    s.fieldName = field
    line = clone.geometryType() == QgsWkbTypes.LineGeometry
    color = {"river": "#1F6E9C", "road": "#1C1C1C", "limit": "#8A8A8A"}.get(role, st["ink"])
    if line:
        many = clone.featureCount() > 400
        s.setFormat(text_format((5.0 if many else 6.6) * k, color, "DemiBold" if role != "river" else "Medium", "serif"))
        s.placement = _placement("Curved")
        s.repeatDistance = .9 * k
        try:
            from qgis.core import Qgis
            s.lineSettings().setPlacementFlags(Qgis.LabelLinePlacementFlag.OnLine)
        except (ImportError, AttributeError, TypeError):
            from qgis.core import QgsLabeling
            s.lineSettings().setPlacementFlags(QgsLabeling.LinePlacementFlag.OnLine)
        s.lineSettings().setMergeLines(True)
        s.maxCurvedCharAngleIn, s.maxCurvedCharAngleOut = 45, -45
    elif clone.geometryType() == QgsWkbTypes.PolygonGeometry:
        tones = ("#1F3A5F", "#A23B2A", "#4B6B3C", "#8A5A2B", "#5B3F6B", "#2B6B70")
        s.setFormat(text_format(12 * k, color, "Bold", "serif"))
        s.isExpression = True
        s.fieldName = "upper(\"%s\")" % field.replace('"', '""')
        s.placement = _placement("Horizontal")
        # el tamaño sale del ancho del polígono en la hoja y del largo del nombre
        flat = "transform($geometry, '%s', '%s')" % (_crs_name(clone.crs()), _crs_name(map_crs))
        wide, high = ("%s(%s) / %.10g * 1000" % (f, flat, denominator) for f in ("bounds_width", "bounds_height"))
        size = "max(5, min(72, (%s) * 0.88 / max(length(\"%s\"), 3) * 4.3, (%s) * 0.45 * 2.83))" % (wide, field.replace('"', '""'), high)
        props = s.dataDefinedProperties()
        group = getattr(QgsPalLayerSettings, "Property", QgsPalLayerSettings)
        props.setProperty(group.Size, QgsProperty.fromExpression(size))
        props.setProperty(group.Color, QgsProperty.fromExpression(
            "array_get(array(%s), $id %% %d)" % (",".join("'%s'" % t for t in tones), len(tones))))
        s.setDataDefinedProperties(props)
        s.centroidInside = True
        s.obstacleSettings().setIsObstacle(False)
    else:
        s.setFormat(text_format((4.4 if clone.featureCount() > 40 else 6.2) * k, st["accent"], "DemiBold", "sans"))
        s.placement = _placement("OverPoint")
    s.priority = 9
    if clone.geometryType() == QgsWkbTypes.PolygonGeometry:     # los nombres grandes van al fondo y no estorban a los demás
        f = s.format()
        f.setOpacity(.8)
        s.setFormat(f)
        s.zIndex = -1
        try:
            from qgis.core import Qgis
            s.placementSettings().setOverlapHandling(Qgis.LabelOverlapHandling.AllowOverlapAtNoCost)
        except (ImportError, AttributeError):
            s.displayAll = True
    if clone.geometryType() == QgsWkbTypes.PolygonGeometry:
        clone.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({
            "color": "0,0,0,0", "style": "no", "outline_color": st["border"], "outline_width": "%g" % (.12 * k)})))
    else:
        clone.setRenderer(QgsNullSymbolRenderer())
    clone.setLabeling(QgsVectorLayerSimpleLabeling(s))
    clone.setLabelsEnabled(True)
    return True


# ------------------------------------------------------------------------------------------------- vistas del mundo
def world_view(view, layers, project):
    """(SRC, extensión) para ver el mundo desde un polo, en un globo o completo, centrado en los datos."""
    wgs = QgsCoordinateReferenceSystem("EPSG:4326")
    pts = []
    for ly in layers:
        box = ly.extent()
        if box.isEmpty() and box.width() <= 0 and box.height() <= 0:
            continue
        t = QgsCoordinateTransform(ly.crs(), wgs, project)
        for i in range(9):
            for j in range(9):
                try:
                    p = t.transform(box.xMinimum() + box.width() * i / 8.0, box.yMinimum() + box.height() * j / 8.0)
                except Exception:  # noqa: BLE001 - QgsCsException: esa esquina no existe en grados
                    continue
                if math.isfinite(p.x()) and abs(p.y()) <= 90:
                    pts.append((p.x(), p.y()))
    if pts:
        whole = max(p[0] for p in pts) - min(p[0] for p in pts) > 200
        lon = 0.0 if whole else (max(p[0] for p in pts) + min(p[0] for p in pts)) / 2.0
        lat = (max(p[1] for p in pts) + min(p[1] for p in pts)) / 2.0
    else:
        lon, lat = -100.0, 20.0
    lon, lat = round(lon, 2), round(lat, 2)
    if view in ("polo sur", "polo norte"):
        sign = -1 if view == "polo sur" else 1
        far = max([90 - sign * p[1] for p in pts] or [70.0])
        far = min(max(far, 25.0), 150.0)
        crs = QgsCoordinateReferenceSystem.fromProj("+proj=laea +lat_0=%d +lon_0=%g +datum=WGS84 +units=m +no_defs" % (90 * sign, lon))
        half = 2 * EARTH * math.sin(math.radians(far / 2.0)) * 1.04
        return crs, QgsRectangle(-half, -half, half, half)
    if view == "globo":
        crs = QgsCoordinateReferenceSystem.fromProj("+proj=ortho +lat_0=%g +lon_0=%g +R=%d +units=m +no_defs" % (
            max(min(lat, 60), -60), lon, int(EARTH)))
        half = EARTH * 1.09
        return crs, QgsRectangle(-half, -half, half, half)
    crs = QgsCoordinateReferenceSystem.fromProj("+proj=eqearth +lon_0=0 +datum=WGS84 +units=m +no_defs")
    return crs, QgsRectangle(-17300000, -8450000, 17300000, 8450000)


def visible_world(context, crs, cv, add):
    """Países recortados a la cara visible del globo: sin esto, los que cruzan la orilla dibujan rayas."""
    from qgis.core import QgsFeature, QgsGeometry, QgsPointXY
    m = re.search(r"\+lat_0=(\S+) \+lon_0=(\S+)", crs.toProj())
    lat0, lon0 = float(m.group(1)), float(m.group(2))
    flat = QgsCoordinateReferenceSystem.fromProj("+proj=laea +lat_0=%g +lon_0=%g +R=%d +units=m +no_defs" % (lat0, lon0, int(EARTH)))
    edge = 2 * EARTH * math.sin(math.radians(89.3 / 2))
    disc = QgsGeometry.fromPointXY(QgsPointXY(0, 0)).buffer(edge, 90)
    out = []
    for lyr in context:
        path = os.path.join(cv.folder, "globo_%s.gpkg" % ("estados" if "estados" in lyr.name() else "paises"))
        t = QgsCoordinateTransform(lyr.crs(), flat, QgsProject.instance())
        t2 = QgsCoordinateTransform(flat, crs, QgsProject.instance())
        mem = QgsVectorLayer("MultiPolygon", lyr.name(), "memory")
        mem.setCrs(crs)
        feats = []
        for f in lyr.getFeatures():
            g = QgsGeometry(f.geometry())
            parts = []
            for part in g.asGeometryCollection() or [g]:
                part = part.densifyByDistance(1.0)
                try:
                    part.transform(t)
                except Exception:  # noqa: BLE001 - QgsCsException en la antípoda
                    continue
                if part.boundingBox().width() > 3.2 * EARTH and not part.isGeosValid():
                    part = part.makeValid()
                part = part.intersection(disc)
                if part.isEmpty():
                    continue
                part = part.densifyByDistance(100000)
                try:
                    part.transform(t2)
                except Exception:  # noqa: BLE001
                    continue
                parts.append(part)
            for part in parts:
                part.convertToMultiType()
                if part.type() != QgsWkbTypes.PolygonGeometry:
                    continue
                new = QgsFeature()
                new.setGeometry(part)
                feats.append(new)
        mem.dataProvider().addFeatures(feats)
        mem.updateExtents()
        out.append(_persist(mem, path, lyr, crs, add))
    return out


def _persist(mem, path, like, crs, add):
    """Guarda una capa temporal para que siga ahí al reabrir el proyecto, con el estilo de `like`."""
    from qgis.core import QgsVectorFileWriter
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName = "GPKG"
    QgsVectorFileWriter.writeAsVectorFormatV3(mem, path, QgsProject.instance().transformContext(), opts)
    lyr = QgsVectorLayer(path, like.name(), "ogr")
    if not lyr.isValid():
        lyr = mem
    lyr.setCrs(crs)
    style = QgsMapLayerStyle()
    style.readFromLayer(like)
    lyr.setRenderer(like.renderer().clone())
    lyr.setCustomProperty(INSET_TAG, True)
    return add(lyr)


def ocean(cv, crs, view, color, add):
    """El océano: un disco en el globo o el contorno del planisferio."""
    from qgis.core import QgsFeature, QgsGeometry, QgsPointXY
    if view == "globo":
        shape = QgsGeometry.fromPointXY(QgsPointXY(0, 0)).buffer(EARTH * .9995, 120)
    else:
        t = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), crs, QgsProject.instance())
        side = [QgsPointXY(-179.999, y) for y in range(-90, 91, 2)] + [QgsPointXY(x, 90) for x in range(-178, 179, 4)] + \
            [QgsPointXY(179.999, y) for y in range(90, -91, -2)] + [QgsPointXY(x, -90) for x in range(178, -179, -4)]
        shape = QgsGeometry.fromPolygonXY([[t.transform(p) for p in side]])
    mem = QgsVectorLayer("Polygon", "Océano", "memory")
    mem.setCrs(crs)
    f = QgsFeature()
    f.setGeometry(shape)
    mem.dataProvider().addFeatures([f])
    mem.updateExtents()
    mem.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"color": color, "outline_style": "no"})))
    return _persist(mem, os.path.join(cv.folder, "oceano.gpkg"), mem, crs, add)


# ------------------------------------------------------------------------------------------------- hoja y tiempo
def page_texture(lay, cv, pw, ph, kind):
    """Papel sobre toda la hoja: grano, pliegues, arrugas u orillas oscuras."""
    from qgis.core import QgsLayoutItemPicture
    from ..core import map_art as A
    from .normed_layout_tools import _place
    mm = min(6.0, 2600.0 / max(pw, ph))
    image = _to_image(A.sheet((int(ph * mm), int(pw * mm)), mm, kind))
    path = os.path.join(cv.folder, "papel_%s.png" % kind)
    image.save(path)
    pic = QgsLayoutItemPicture(lay)
    pic.setId("Papel")
    pic.setPicturePath(path)
    modes = getattr(QgsLayoutItemPicture, "ResizeMode", QgsLayoutItemPicture)
    pic.setResizeMode(modes.Stretch)
    _place(pic, (0, 0, pw, ph))
    lay.addLayoutItem(pic)
    pic.setLocked(True)
    return pic


def year_of(value):
    """Año de una fecha, un número o un texto («2017-09-19», 2017.0, 20170919)."""
    if value is None:
        return None
    for name in ("date", "year"):
        got = getattr(value, name, None)
        if callable(got):
            try:
                y = got()
                y = y.year() if hasattr(y, "year") and callable(y.year) else getattr(y, "year", y)
                if isinstance(y, int):
                    return y if 0 < y < 3000 else None
            except (TypeError, ValueError):
                pass
    m = re.search(r"(?<!\d)(1[5-9]\d\d|20\d\d)(?=\D|\d{4}\b|$)", str(value))
    return int(m.group(1)) if m else None


def time_field(lyr, asked=None):
    names = [f.name() for f in lyr.fields()]
    if asked and S.normalize(str(asked)) not in ("si", "true", "yes"):
        want = S.normalize(str(asked))
        return next((n for n in names if S.normalize(n) == want), None)
    for rx in (r"^(?:ano|year|anio|season|temporada)$", r"fecha|date|time|\bdia\b", r"\bano\b|year|anio"):
        for n in names:
            if re.search(rx, S.normalize(n).replace("_", " ")):
                return n
    return None


def time_chart(lay, lyr, field, rect, st, k):
    """Barras de cuántos registros hay por año (o por periodo) al pie del mapa. → texto del periodo o None."""
    from collections import Counter
    from qgis.core import QgsFeatureRequest
    from .map_design_tools import _block, _text, text_format
    req = QgsFeatureRequest()
    req.setSubsetOfAttributes([field], lyr.fields())
    years = Counter(y for y in (year_of(f[field]) for f in lyr.getFeatures(req)) if y)
    if len(years) < 2:
        return None
    first, last = min(years), max(years)
    step = next(s for s in (1, 2, 5, 10, 20, 25, 50) if (last - first + 1) / s <= 90 or s == 50)
    start = first // step * step
    n = (last - start) // step + 1
    bars = [sum(years.get(start + i * step + j, 0) for j in range(step)) for i in range(n)]
    x, y, w, h = rect
    top = max(bars)
    wide = w / n
    small = text_format(6.2 * k, st["muted"])
    for i, v in enumerate(bars):
        if v:
            _block(lay, (x + i * wide, y + h * (1 - v / top), wide * .78, h * v / top), st["accent"] if v == top else st["point"], "Tiempo %d" % i)
    every = max(1, int(math.ceil(n / max(w / (15.0 * k), 1))))
    for i in range(0, n, every):
        _text(lay, str(start + i * step), (x + i * wide, y + h + .8 * k, 14 * k, 4 * k), small, "Año %d" % i)
    best = bars.index(top)
    peak = start + best * step
    label = str(peak) if step == 1 else "%d–%d" % (peak, peak + step - 1)
    px = min(max(x + best * wide - 15 * k, x), x + w - 30 * k)
    _text(lay, "%s: %s" % (label, S.number(top)), (px, y - 4.4 * k, 30 * k, 4 * k), text_format(6.6 * k, st["accent"], "DemiBold"), "Máximo")
    return "%d–%d" % (first, last)
