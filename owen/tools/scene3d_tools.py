"""Vistas y modelos 3D: `view_3d` abre el terreno en la vista 3D de QGIS; `export_3d` lo guarda como página web, GLB o STL.

Las dos parten de la misma escena: un rectángulo, su terreno (un MDE del proyecto o Copernicus de 30 m) y los edificios con altura (una
capa del proyecto u Overture Maps). Todo queda en `<descargas>/Vistas_3D/<zona>/`.
"""
import json
import math
import os
from pathlib import Path
import re

from ..core import scene3d as S
from ..core import symbol3d
from ..core.i18n import lang, tr
from ..core.text import normalize
from . import scene_view
from .registry import RISK_EDIT, Param, ToolError

FOLDER = "Vistas_3D"
MIN_SIDE, MAX_SIDE = 200, 600000            # metros
MAX_CELLS = 4000                             # por lado: QGIS sólo lee la parte que se ve, así que el terreno conserva su detalle
AUTO_BUILDINGS, MAX_BUILDINGS_SIDE = 6000, 15000
_DEM = re.compile(r"\b(?:mde|mdt|dem|dtm|cem|srtm|elev\w*|altitud|relieve|terreno|alos|lidar|copernicus)\b")
_DERIVED = re.compile(r"\b(?:sombreado|pendientes?|slope|hillshade|aspect|orientacion|curvatura|rugosidad|reclas\w*)\b")


def _transform(source, target):
    from qgis.core import QgsCoordinateTransform, QgsProject
    return QgsCoordinateTransform(source, target, QgsProject.instance())


def _is_raster(layer):
    from qgis.core import QgsRasterLayer
    from . import rkit
    return isinstance(layer, QgsRasterLayer) and layer.crs().isValid() and os.path.exists(rkit.source_path(layer))


def _named_dem(qtools, area):
    """La zona es una capa ráster de alturas («muéstrame Sierra en 3D»): una banda con decimales o su nombre lo dice."""
    from qgis.core import Qgis
    if not area:
        return None
    try:
        layer = qtools.resolve_layer(area)
    except ToolError:
        return None
    if not _is_raster(layer) or layer.bandCount() != 1:
        return None
    name = normalize(layer.name()).replace("_", " ")
    kind = layer.dataProvider().dataType(1)
    numbers = kind in (Qgis.DataType.Float32, Qgis.DataType.Float64, Qgis.DataType.Int16)
    return layer if (numbers or _DEM.search(name)) and not _DERIVED.search(name) else None


def _own_dem(rect, crs):
    """El MDE del proyecto que cubre toda la zona, el más fino. Se reconoce por su nombre."""
    from .qgis_tools import own_layers
    found = []
    for layer in own_layers():
        name = normalize(layer.name()).replace("_", " ")
        if not _is_raster(layer) or layer.bandCount() != 1 or not _DEM.search(name) or _DERIVED.search(name):
            continue
        box = _transform(layer.crs(), crs).transformBoundingBox(layer.extent())
        if box.buffered(box.width() / max(1, layer.width())).contains(rect):
            found.append((box.width() / max(1, layer.width()), layer))
    return min(found, key=lambda f: f[0])[1] if found else None


def _expression(layer, height):
    """(expresión de altura en metros, explicación). `height`: metros, un campo o nada (se busca un campo de altura o de pisos)."""
    from qgis.core import QgsExpression
    names = layer.fields().names()
    if height not in (None, ""):
        text = str(height).strip()
        m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(?:m|metros|meters|metres)?", text)
        if m:
            return m[1].replace(",", "."), tr("Todos los edificios miden %s m, como pediste.") % m[1]
        field = next((n for n in names if normalize(n) == normalize(text)), None)
        if field is None:
            raise ToolError("La capa «%s» no tiene el campo «%s». Campos: %s." % (layer.name(), text, ", ".join(names[:15])))
        by_floor = S.FLOOR_FIELD.match(field)
        return "to_real(%s)%s" % (QgsExpression.quotedColumnRef(field), "*%g" % S.FLOOR if by_floor else ""), \
            tr("Alturas del campo «%s», a %.1f m por piso.") % (field, S.FLOOR) if by_floor else tr("Alturas del campo «%s», en metros.") % field
    tall, floors = (next((n for n in names if rx.match(n)), None) for rx in (S.HEIGHT_FIELD, S.FLOOR_FIELD))
    if not tall and not floors:
        raise ToolError("La capa «%s» no dice cuánto miden sus edificios. Dime una altura («de 6 m») o un campo." % layer.name())
    parts = (["nullif(to_real(%s),0)" % QgsExpression.quotedColumnRef(tall)] if tall else []) + \
        (["nullif(to_real(%s),0)*%g" % (QgsExpression.quotedColumnRef(floors), S.FLOOR)] if floors else [])
    return "coalesce(%s)" % ", ".join(parts + ["%g" % S.UNKNOWN]), ""


def _heights(layer, expression, rect, crs):
    """[(geometría en el SRC de la escena, altura)] de los edificios que tocan el rectángulo, y cuántos no tienen altura propia."""
    from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils, QgsFeatureRequest
    exp = QgsExpression(expression)
    context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    exp.prepare(context)
    own = QgsExpression(re.sub(r", [\d.]+\)$", ", 0)", expression)) if expression.startswith("coalesce(") else None
    if own is not None:
        own.prepare(context)
    to_scene = _transform(layer.crs(), crs)
    out, guessed = [], 0
    request = QgsFeatureRequest().setFilterRect(_transform(crs, layer.crs()).transformBoundingBox(rect))
    for f in layer.getFeatures(request):
        if not f.hasGeometry():
            continue
        context.setFeature(f)
        value = exp.evaluate(context)
        try:
            value = float(value)
        except (TypeError, ValueError):          # NULL
            continue
        if not value > 0:
            continue
        if own is not None and not own.evaluate(context):
            guessed += 1
        g = f.geometry()
        g.transform(to_scene)
        out.append((g, value))
    return out, guessed


def _folder(zone, rect, epsg):
    """Carpeta de la zona; si el nombre ya es de otro rectángulo, «_2»…"""
    from .conabio_tools import _root
    base = Path(_root()) / FOLDER
    slug = re.sub(r"[^\w\-]+", "_", normalize(zone.name)).strip("_")[:50] or "zona"
    box = [epsg] + [round(v) for v in (rect.xMinimum(), rect.yMinimum(), rect.xMaximum(), rect.yMaximum())]
    k = 1
    while True:
        folder = base / (slug if k == 1 else "%s_%d" % (slug, k))
        note = folder / "escena.json"
        try:
            if json.loads(note.read_text(encoding="utf-8"))["rectangulo"] == box:
                return folder
        except (OSError, ValueError, KeyError):
            if not folder.exists():
                folder.mkdir(parents=True)
                note.write_text(json.dumps({"zona": zone.name, "rectangulo": box}, ensure_ascii=False), encoding="utf-8")
                return folder
        k += 1


def _loaded(path):
    """La capa del proyecto que ya usa ese archivo."""
    from .qgis_tools import own_layers
    want = os.path.normcase(os.path.abspath(str(path)))
    return next((x for x in own_layers() if os.path.normcase(os.path.abspath(x.source().split("|")[0])) == want), None)


def _reduce(ds):
    """Copias reducidas: así la vista lejana no lee todo el archivo."""
    side = max(ds.RasterXSize, ds.RasterYSize)
    if side > 1000:
        ds.BuildOverviews("AVERAGE", [2 ** k for k in range(1, 6) if side / 2 ** k > 200])


def _filled(path, z, level):
    """Copia del terreno con los huecos a esa altitud."""
    import numpy as np
    from osgeo import gdal
    from . import background
    target = path.with_name(path.stem + "_sin_huecos.tif")
    if target.exists() and target.stat().st_mtime >= path.stat().st_mtime:
        return target
    target = Path(background.free_file(str(target)))
    source = gdal.Open(str(path))
    ds = gdal.GetDriverByName("GTiff").CreateCopy(str(target), source, 0, ["COMPRESS=DEFLATE", "TILED=YES"])
    ds.GetRasterBand(1).WriteArray(np.where(np.isfinite(z), z, level))
    ds.GetRasterBand(1).ComputeStatistics(False)
    _reduce(ds)
    return target


class _Prepared:
    pass


def _prepare(qtools, area, dem, buildings, layer, height):
    """Reúne los datos de la escena. Las capas nuevas se crean sin agregarlas al proyecto."""
    from qgis.core import QgsCoordinateReferenceSystem, QgsRasterLayer, QgsRectangle, QgsVectorLayer
    from . import background, rkit, world_fetch, world_zone
    out = _Prepared()
    out.notes, out.credits, out.new = [], [], []
    own = None
    if layer:
        own = qtools.resolve_layer(layer, vector=True)
        if int(getattr(own.geometryType(), "value", own.geometryType())) != 2:
            raise ToolError("Para levantar edificios necesito polígonos; «%s» no lo es." % own.name())
        if not own.crs().isValid():
            raise ToolError("«%s» no tiene sistema de referencia. Asígnalo antes de verla en 3D." % own.name())
        out.expression, why = _expression(own, height)
    if not area and own is not None:             # sólo la capa: su rectángulo con un margen
        zone = world_zone.resolve(qtools, own.id())
        zone.name = own.name()
    else:
        zone = world_zone.resolve(qtools, area or "vista del mapa")
    if zone.note:
        out.notes.append(zone.note)
    wgs = QgsCoordinateReferenceSystem("EPSG:4326")
    epsg = world_fetch.utm(zone.box)
    crs = QgsCoordinateReferenceSystem("EPSG:%d" % epsg)
    try:
        r = _transform(wgs, crs).transformBoundingBox(QgsRectangle(*zone.box))
    except Exception as exc:  # noqa: BLE001 - QgsCsException: la zona no cabe en una zona UTM
        raise ToolError("La zona es demasiado grande para verla en 3D. Elige un municipio, una sierra o una vista más cercana.") from exc
    if own is not None and not area:
        r = r.buffered(max(30.0, .15 * max(r.width(), r.height())))
    side = max(r.width(), r.height())
    if not math.isfinite(side) or side > MAX_SIDE:
        raise ToolError("La zona mide %.0f km de lado y el 3D llega a %d km. Elige un municipio, una sierra o una vista más cercana." % (
            side / 1000 if math.isfinite(side) else 99999, MAX_SIDE // 1000))
    grow = lambda size: max(0.0, max(MIN_SIDE, side / 8) - size) / 2  # noqa: E731 - ni diminuta ni una tira
    r = QgsRectangle(r.xMinimum() - grow(r.width()), r.yMinimum() - grow(r.height()), r.xMaximum() + grow(r.width()), r.yMaximum() + grow(r.height()))
    side = max(r.width(), r.height())
    # ---- terreno
    raster = qtools.resolve_layer(dem) if dem else _named_dem(qtools, area) or _own_dem(r, crs)
    if raster is not None and not _is_raster(raster):
        raise ToolError("«%s» no sirve como MDE: hace falta un ráster guardado en el equipo y con sistema de coordenadas." % raster.name())
    if raster is not None:
        box = _transform(raster.crs(), crs).transformBoundingBox(raster.extent())
        if not box.intersects(r):
            raise ToolError("El MDE «%s» no cubre %s." % (raster.name(), zone.name))
        cell = max(box.width() / max(1, raster.width()), side / MAX_CELLS)
    else:
        cell = max(30.0, side / MAX_CELLS)
    cols, rows = max(8, math.ceil(r.width() / cell)), max(8, math.ceil(r.height() / cell))
    r = QgsRectangle(r.xMinimum(), r.yMaximum() - rows * cell, r.xMinimum() + cols * cell, r.yMaximum())
    folder = _folder(zone, r, epsg)
    if raster is not None:
        path = folder / ("terreno_%s.tif" % (re.sub(r"\W+", "_", normalize(raster.name()))[:40] or "mde"))
        out.credits.append(tr("Terreno: capa «%s»") % raster.name())
    else:
        path = folder / "terreno_copernicus.tif"
        out.credits.append(tr("Terreno: Copernicus DEM GLO-30 (ESA)"))
    source = rkit.source_path(raster) if raster is not None else None
    bounds = (r.xMinimum(), r.yMinimum(), r.xMaximum(), r.yMaximum())

    def ground(_progress, _stop):
        from osgeo import gdal, osr
        from ..core import global_rasters as gr
        from .global_raster_tools import _remote
        from .route_tools import _mosaic, _wgs_box
        srs = osr.SpatialReference()
        srs.ImportFromEPSG(epsg)
        common = dict(dstSRS=srs.ExportToWkt(), outputBounds=bounds, xRes=cell, yRes=cell)
        fresh = path.exists() and (source is None or os.path.getmtime(source) <= path.stat().st_mtime)
        ds = gdal.Open(str(path)) if fresh else _mosaic(
            [source] if source else gr.tiles("copernicus_dem", _wgs_box(bounds, epsg)), path, "cubicspline" if source is None else "bilinear",
            -9999, gdal.GDT_Float32, common, (lambda p: p) if source else _remote)
        if ds is None:
            raise ToolError("No pude leer el MDE en la zona." if source else
                            "No pude bajar el terreno. Revisa tu conexión o usa un MDE tuyo: «con el MDE …».")
        if not fresh:
            _reduce(ds)
        return ds.ReadAsArray().astype("float32")
    if source and path.exists() and os.path.getmtime(source) > path.stat().st_mtime:
        path = Path(background.free_file(str(path)))        # el MDE cambió: se vuelve a recortar
    import numpy as np
    z = background.run_function(ground, tr("Preparo el terreno…"))
    z[(z == -9999) | (z < -500) | (z > 9000)] = np.nan
    if not np.isfinite(z).any():
        raise ToolError("El MDE no tiene datos en la zona." if source else "No hay terreno en la zona: ¿es mar abierto?")
    out.gaps = float(np.mean(~np.isfinite(z)))
    level = float(np.nanmin(z))
    if source is None:                           # Copernicus no trae las cuadrículas que son sólo mar
        level = max(level, min(0.0, level + 50))
    elif out.gaps > .02:
        out.notes.append(tr("El terreno no tiene datos en %.0f %% de la zona; ahí quedó al nivel más bajo.") % (100 * out.gaps))
    if out.gaps:                                 # la vista 3D y sus paredes necesitan un terreno sin huecos
        path = _filled(path, z, level)
    out.dem = path
    # ---- edificios
    out.buildings, out.items = None, []
    if own is not None:
        out.buildings = own
        out.items, guessed = _heights(own, out.expression, r, crs)
        if why:
            out.notes.append(why)
        if not out.items:
            raise ToolError("Ningún polígono de «%s» tiene altura dentro de la zona." % own.name())
        out.credits.append(tr("Edificios: capa «%s»") % own.name())
    elif buildings or (buildings is None and side <= AUTO_BUILDINGS):
        guessed = _overture(out, zone, r, crs, side, folder, asked=bool(buildings), vector=QgsVectorLayer)
    if out.items:
        out.guessed = guessed
        if guessed:
            out.notes.append(tr("%d de %d edificios no tienen altura en los datos; los puse de %g m.") % (guessed, len(out.items), S.UNKNOWN))
    out.zone, out.rect, out.crs, out.epsg, out.side, out.cell, out.z, out.folder = zone, r, crs, epsg, side, cell, z, folder
    return out


def _overture(out, zone, rect, crs, side, folder, asked, vector):
    """Edificios de Overture Maps. Si no se pidieron y algo falla, la vista sale sin ellos y se dice."""
    from qgis.core import QgsCoordinateReferenceSystem, QgsGeometry
    from . import background, world_fetch
    if side > MAX_BUILDINGS_SIDE:
        raise ToolError("Los edificios se pueden ver en zonas de hasta %d km de lado, y ésta mide %.0f km. Acerca el mapa a un barrio." % (
            MAX_BUILDINGS_SIDE // 1000, side / 1000))
    path = folder / "edificios.gpkg"
    layer = _loaded(path)
    if layer is None and not path.exists():
        g = QgsGeometry.fromRect(rect)
        g.transform(_transform(crs, QgsCoordinateReferenceSystem("EPSG:4326")))
        b = g.boundingBox()
        part = str(folder / "edificios.part.gpkg")
        try:
            if os.path.exists(part):
                os.remove(part)
            found = world_fetch.wait(lambda: world_fetch.vectors("edificios", g.asWkt(9), (b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum()),
                                                                 part), tr("Edificios"))
            if found["layers"].get("polygon"):
                os.replace(part, str(path))
        except background.Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - sin edificios la vista sigue sirviendo
            if asked:
                raise
            out.notes.append(tr("Salió sin edificios: no pude bajarlos (%s).") % str(exc).split("\n")[0][:140])
            return 0
    if layer is None and path.exists():
        layer = vector("%s|layername=edificios_polygon" % path, "%s · %s" % (tr("Edificios"), zone.name), "ogr")
        if not layer.isValid():
            raise ToolError("Se descargó, pero QGIS no pudo abrir %s." % path)
        from .world_tools import _style_vector
        _style_vector(layer, "edificios", "polygon")
        out.new.insert(0, layer)
    if layer is None:
        if asked:
            out.notes.append(tr("Overture Maps no tiene edificios en esta zona."))
        return 0
    out.buildings = layer
    out.expression, _why = _expression(layer, None)
    out.items, guessed = _heights(layer, out.expression, rect, crs)
    out.credits.append(tr("Edificios: Overture Maps, OpenStreetMap y otros (ODbL)"))
    return guessed


def _drape(qtools, prepared):
    """Capas que visten el terreno: las encendidas del mapa, sin los edificios que se levantan. Abajo, siempre el relieve."""
    from qgis.core import QgsRasterLayer
    import numpy as np
    relief = QgsRasterLayer(str(prepared.dem), tr("Relieve"))
    scene_view.tint(relief, float(np.nanmin(prepared.z)), float(np.nanmax(prepared.z)))
    prepared.relief = relief                     # quien la dibuja no la conserva
    layers = []
    if qtools.iface is not None:
        canvas = qtools.active_canvas() if hasattr(qtools, "active_canvas") else qtools.iface.mapCanvas()
        layers = [x for x in canvas.layers() if x is not prepared.buildings and x.crs().isValid()]
    return layers + [relief]


def _picture(prepared, layers):
    """Imagen del mapa sobre el rectángulo, en JPEG."""
    from qgis.core import QgsMapRendererParallelJob, QgsMapSettings, QgsProject
    from qgis.PyQt.QtCore import QBuffer, QByteArray, QEventLoop, QIODevice, QSize
    from qgis.PyQt.QtGui import QColor
    big = 2048
    w, h = prepared.rect.width(), prepared.rect.height()
    ms = QgsMapSettings()
    ms.setDestinationCrs(prepared.crs)
    ms.setTransformContext(QgsProject.instance().transformContext())
    ms.setLayers(layers)
    ms.setBackgroundColor(QColor("#ffffff"))
    ms.setOutputSize(QSize(max(64, round(big * w / max(w, h))), max(64, round(big * h / max(w, h)))))
    ms.setOutputDpi(120)
    ms.setExtent(prepared.rect)
    job = QgsMapRendererParallelJob(ms)
    loop = QEventLoop()
    job.finished.connect(loop.quit)
    job.start()
    if job.isActive():
        loop.exec() if hasattr(loop, "exec") else loop.exec_()
    job.waitForFinished()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(getattr(QIODevice, "OpenModeFlag", QIODevice).WriteOnly)
    if not job.renderedImage().save(buffer, "JPG", 88):
        return None
    return bytes(data)


def _model(qtools, prepared, exaggeration):
    """La escena completa, lista para escribirse en un archivo."""
    layers = _drape(qtools, prepared)
    scene = S.Scene(prepared.z, prepared.cell, prepared.zone.name, _picture(prepared, layers), "", exaggeration)
    cx, cy = prepared.rect.center().x(), prepared.rect.center().y()
    items = prepared.items
    if len(items) > S.MAX_BUILDINGS:
        prepared.notes.append(tr("Puse los %d edificios más grandes de %d para que el archivo abra bien.") % (S.MAX_BUILDINGS, len(items)))
        items = sorted(items, key=lambda i: -i[0].area())[:S.MAX_BUILDINGS]
    for g, height in items:
        for part in (g.asMultiPolygon() if g.isMultipart() else [g.asPolygon()]):
            if part:
                if sum(len(ring) for ring in part) > 400:
                    from qgis.core import QgsGeometry
                    slim = QgsGeometry.fromPolygonXY(part).simplify(1.0)
                    part = slim.asPolygon() if not slim.isMultipart() and slim.asPolygon() else part
                scene.add_building([[(p.x() - cx, p.y() - cy) for p in ring] for ring in part], height)
    if scene.skipped:
        prepared.notes.append(tr("%d edificios no se incluyeron: se salen del borde o su contorno se cruza.") % scene.skipped)
    extra = [x.metadata().rights()[0] for x in layers[:-1] if x.metadata().rights()]
    if any("openstreetmap" in x.source().lower() for x in layers[:-1]):
        extra.append("© OpenStreetMap")
    scene.credit = " · ".join(dict.fromkeys(prepared.credits + extra))
    return scene


def _write(scene, prepared, kinds, side, size):
    files, scale = [], None
    stamp = "_x%g" % scene.ex
    for kind in kinds:
        base = Path(S.FORMATS[kind])
        path, k = prepared.folder / (base.stem + stamp + base.suffix), 2
        while path.exists():
            path, k = prepared.folder / ("%s%s_%d%s" % (base.stem, stamp, k, base.suffix)), k + 1
        if kind == "pagina":
            words = {"help": tr("Arrastra para girar, usa la rueda o dos dedos para acercar y el botón derecho para moverte."), "north": tr("Ver hacia el norte"),
                     "relief": tr("Relieve"), "buildings": tr("Edificios"), "home": tr("Vista inicial"), "save": tr("Guardar imagen"),
                     "nogl": tr("Este navegador no puede mostrar 3D. Abre el archivo en Chrome, Edge o Firefox.")}
            S.write_html(scene, str(path), words, lang(), side)
        elif kind == "glb":
            S.write_glb(scene, str(path))
        else:
            scale = S.write_stl(scene, str(path), size)
        files.append(str(path))
    return files, scale


def _open_page(path):
    from qgis.PyQt.QtCore import QUrl
    from qgis.PyQt.QtGui import QDesktopServices
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


# ------------------------------------------------------------------ herramientas
def register(qtools):
    shared = [Param("area", "string", "zona: «vista del mapa», capa, carta, municipio, cerro o «lat, lon, 3 km»; sin decirla, la vista del mapa", required=False),
              Param("buildings", "boolean", "true = con edificios de Overture Maps; false = sin edificios; sin decirlo, sólo en zonas de hasta 6 km",
                    required=False),
              Param("layer", "string", "capa de polígonos del proyecto que se levanta con altura (edificios, manzanas, lotes)", required=False),
              Param("height", "string", "altura de esa capa: un campo (altura o pisos) o metros", required=False),
              Param("exaggeration", "number", "cuántas veces se estira el relieve (1 a 10); sin decirlo, se elige", required=False),
              Param("look_from", "string", "desde dónde se mira: norte, sur, este, oeste, noreste, noroeste, sureste, suroeste o arriba", required=False),
              Param("dem", "string", "MDE del proyecto; sin decirlo, el que cubra la zona o Copernicus de 30 m", required=False)]
    names = {"zona": "area", "lugar": "area", "place": "area", "edificios": "buildings", "capa": "layer", "altura": "height", "exageracion": "exaggeration",
             "vertical_scale": "exaggeration", "desde": "look_from", "from": "look_from", "camera": "look_from", "mde": "dem", "formato": "format", "tamano": "size_mm"}

    def ready(area, buildings, layer, height, exaggeration, look_from, dem):
        side = S.side_of(look_from) if look_from else "sur"
        if side is None:
            raise ToolError("No entendí desde dónde mirar. Usa norte, sur, este, oeste, noreste, noroeste, sureste, suroeste o arriba.")
        if exaggeration is not None and not 1 <= float(exaggeration) <= 10:
            raise ToolError("La exageración del relieve va de 1 a 10.")
        prepared = _prepare(qtools, area, dem, buildings, layer, height)
        ex = float(exaggeration) if exaggeration else S.auto_exaggeration(prepared.z, prepared.side)
        S.LAST.clear()
        S.LAST.update({k: v for k, v in dict(area=area, buildings=buildings, layer=layer, height=height, exaggeration=ex, look_from=look_from,
                                             dem=dem).items() if v is not None})
        # la próxima vez, el mismo rectángulo aunque el mapa se haya movido
        if not area and not layer or re.match(world_view(), normalize(str(area or ""))):
            S.LAST["area"] = ", ".join("%.6f" % v for v in prepared.zone.box)
        return prepared, ex, side

    def world_view():
        from .world_zone import VIEW
        return VIEW

    def facts(prepared, ex):
        import numpy as np
        low, high = float(np.nanmin(prepared.z)), float(np.nanmax(prepared.z))
        text = tr("%s: %.1f × %.1f km, de %.0f a %.0f m de altitud, con el relieve ×%g.") % (
            prepared.zone.name, prepared.rect.width() / 1000, prepared.rect.height() / 1000, low, high, ex)
        if prepared.items:
            text += " " + tr("Lleva %d edificios.") % len(prepared.items)
        return text

    def change(book, sid, exaggeration, look_from, walls):
        side = S.side_of(look_from) if look_from else None
        if look_from and side is None:
            raise ToolError("No entendí desde dónde mirar. Usa norte, sur, este, oeste, noreste, noroeste, sureste, suroeste o arriba.")
        if exaggeration is not None and not 1 <= float(exaggeration) <= 10:
            raise ToolError("La exageración del relieve va de 1 a 10.")
        old = {k: book.scenes[sid].data[k] for k in ("exaggeration", "side", "walls")}
        book.show(sid)
        book.change(sid, exaggeration=exaggeration, side=side, walls=walls)
        qtools._push_undo(tr("vista 3D"), lambda: book.change(sid, **old))
        said = []
        if exaggeration is not None:
            said.append(tr("relieve ×%g") % float(exaggeration))
        if side:
            said.append(tr("vista desde arriba") if side == "arriba" else tr("vista desde el %s") % tr(side))
        if walls is not None:
            said.append(tr("con paredes") if walls else tr("sin paredes"))
        return {"message": tr("Listo, la escena «%s» quedó así: %s.") % (book.name(sid), ", ".join(said)), "layers": []}

    @qtools.registry.tool(
        "view_3d", "Abre una zona en 3D: el relieve con el mapa encima y los edificios con su altura. Consigue solo el terreno y los edificios. "
                   "También cambia la escena que ya está abierta.",
        shared + [Param("walls", "boolean", "true = paredes macizas en los bordes; false = sin ellas", required=False)], risk=RISK_EDIT, aliases=names)
    def view_3d(area=None, buildings=None, layer=None, height=None, exaggeration=None, look_from=None, dem=None, walls=None):
        from qgis.core import QgsProject
        book = scene_view.book()
        sid = book.current() if book is not None else None
        changes = [v for v in (exaggeration, look_from, walls) if v is not None]
        if not area and not layer and not dem and (changes or buildings is not None):
            if sid and buildings is None:            # sólo se mueve la escena abierta: no hay nada que volver a preparar
                return change(book, sid, exaggeration, look_from, walls)
            area, layer, height, dem = (S.LAST.get(k) for k in ("area", "layer", "height", "dem"))
            exaggeration, look_from = exaggeration or S.LAST.get("exaggeration"), look_from or S.LAST.get("look_from")
            if buildings is False:
                layer = height = None
        prepared, ex, side = ready(area, buildings, layer, height, exaggeration, look_from, dem)
        project, new = QgsProject.instance(), prepared.new
        layer3d = prepared.buildings
        had = layer3d.renderer3D().clone() if layer3d is not None and layer3d not in new and layer3d.renderer3D() is not None else None
        native = scene_view.ready(qtools.iface)
        for x in new:
            project.addMapLayer(x, False)
            project.layerTreeRoot().insertLayer(0, x)
            qtools.mark_result(x)
        files, lines, sid, fresh = [], [], None, False
        if native:
            if layer3d is not None:
                scene_view.raise_buildings(layer3d, prepared.expression)
                node = project.layerTreeRoot().findLayer(layer3d.id())
                if node is not None:
                    node.setItemVisibilityCheckedParentRecursive(True)
            r = prepared.rect
            try:
                sid, fresh = scene_view.start(qtools.iface).open(
                    {"name": prepared.zone.name, "dem": str(prepared.dem), "rect": [r.xMinimum(), r.yMinimum(), r.xMaximum(), r.yMaximum()],
                     "epsg": prepared.epsg, "exaggeration": ex, "side": side, "walls": walls is not False if walls is not None or not sid
                     else bool(book.scenes[sid].data["walls"]),
                     "buildings": layer3d.id() if layer3d is not None else None, "expression": prepared.expression if layer3d is not None else None,
                     "source_layer": layer or None,
                     "request": {k: v for k, v in S.LAST.items() if k in ("area", "layer", "height", "dem", "buildings")}})
                lines.append(tr("Abrí la escena 3D en su propia pestaña.") if fresh else tr("Actualicé la escena 3D."))
            except scene_view.Unavailable as exc:
                native = False
                prepared.notes.append(str(exc))
        if not native:
            files, _s = _write(_model(qtools, prepared, ex), prepared, ["pagina"], side, 150)
            _open_page(files[0])
            lines.append(tr("Abrí el modelo 3D en tu navegador, porque esta versión de QGIS no deja preparar su vista 3D."))
        ids = [x.id() for x in new]

        def undo():
            if fresh and scene_view.book() is not None:
                scene_view.book().delete(sid)
            if native and layer3d is not None and layer3d.id() not in ids and project.mapLayer(layer3d.id()):
                layer3d.setRenderer3D(had)
            project.removeMapLayers([i for i in ids if project.mapLayer(i)])
        qtools._push_undo(tr("vista 3D"), undo)
        lines += [facts(prepared, ex)] + prepared.notes
        if native:
            lines.append(tr("Gira con el botón central del ratón, o con Mayús y arrastrar, y acerca con la rueda."))
        return {"message": "\n".join(lines), "layers": [x.name() for x in new], "files": files, "exaggeration": ex,
                "folder": str(prepared.folder), **({"path": files[0]} if files else {})}

    @qtools.registry.tool(
        "export_3d", "Guarda un modelo 3D de una zona: página web que se gira con el dedo y abre sin Internet, GLB para Blender o maqueta STL para "
                     "impresora 3D.",
        [Param("format", "string", "pagina, glb, stl o todos", required=False, default="pagina", enum=["pagina", "glb", "stl", "todos"])] + shared
        + [Param("size_mm", "number", "lado mayor de la maqueta STL en milímetros", required=False, default=150)], risk=RISK_EDIT, aliases=names)
    def export_3d(format="pagina", area=None, buildings=None, layer=None, height=None, exaggeration=None, look_from=None, dem=None, size_mm=150):  # noqa: A002
        kinds = list(S.FORMATS) if format == "todos" else [format or "pagina"]
        if "stl" in kinds and not 20 <= float(size_mm or 150) <= 1000:
            raise ToolError("La maqueta puede medir de 20 a 1000 mm por lado.")
        if not area and not layer and S.LAST:        # «guárdalo para imprimir»: la escena que se está viendo
            area, layer, height, dem = (S.LAST.get(k) for k in ("area", "layer", "height", "dem"))
            buildings = S.LAST.get("buildings") if buildings is None else buildings
            exaggeration, look_from = exaggeration or S.LAST.get("exaggeration"), look_from or S.LAST.get("look_from")
        prepared, ex, side = ready(area, buildings, layer, height, exaggeration, look_from, dem)
        scene = _model(qtools, prepared, ex)
        files, scale = _write(scene, prepared, kinds, side, float(size_mm or 150))
        said = {"pagina": tr("Página web: ábrela con doble clic o mándala al teléfono; no necesita Internet."),
                "glb": tr("GLB: para Blender o el Visor 3D de Windows."),
                "stl": tr("STL: maqueta de %g mm de lado, escala 1:%s.") % (float(size_mm or 150), "{:,.0f}".format(scale or 0).replace(",", " "))}
        lines = [tr("Guardé el modelo 3D."), facts(prepared, ex)] + [said[k] for k in kinds] + prepared.notes + [scene.credit + "."]
        if kinds == ["pagina"] and qtools.iface is not None:
            _open_page(files[0])
        return {"message": "\n".join(lines), "files": files, "path": files[0], "folder": str(prepared.folder), "exaggeration": ex,
                "buildings": len(scene.buildings)}

    @qtools.registry.tool(
        "relief_3d", "Relieve con volumen en la escena 3D abierta: terrazas apiladas (maqueta de capas) o curvas de nivel gruesas a su altura.",
        [Param("kind", "string", "terrazas o curvas", enum=["terrazas", "curvas"]),
         Param("interval", "number", "metros entre un escalón y otro; sin decirlo, se elige", required=False)],
        risk=RISK_EDIT, aliases={"tipo": "kind", "intervalo": "interval"})
    def relief_3d(kind, interval=None):
        from qgis.core import QgsProject
        book = _book()
        sid = book.current()
        layer, step, count = book.relief(sid, kind, interval)
        qtools.mark_result(layer)
        book.show(sid)
        qtools._push_undo(tr("relieve con volumen"), lambda i=layer.id(): QgsProject.instance().removeMapLayer(i) if QgsProject.instance().mapLayer(i) else None)
        text = tr("Agregué %d terrazas a «%s», una cada %g m.") if kind == "terrazas" else tr("Agregué curvas con volumen en %d altitudes a «%s», una cada %g m.")
        return {"message": text % (count, book.name(sid), step), "layers": [layer.name()], "interval": step}

    @qtools.registry.tool(
        "style_3d", "Cómo se ve una capa en la escena 3D: levantar polígonos con un campo o metros, líneas como muro o tubo, puntos como esfera, "
                    "cilindro, cono o cubo; o dejarla plana.",
        [Param("layer", "string", "capa de puntos, líneas o polígonos"),
         Param("height", "string", "altura de la extrusión: un campo, metros o una expresión", required=False),
         Param("unit", "string", "unidad de la altura", required=False, enum=["m", "pisos", "km", "ft"]),
         Param("form", "string", "líneas: franja, muro, tubo o simple; puntos: esfera, cilindro, cono, cubo, toro, plano o simbolo", required=False),
         Param("size", "number", "tamaño de la forma, ancho de la línea o alto del muro, en metros", required=False),
         Param("offset", "number", "metros que se sube o se baja la capa", required=False),
         Param("color", "string", "un color para toda la capa; sin decirlo, los colores del mapa", required=False),
         Param("opacity", "number", "opacidad de 0 a 100", required=False),
         Param("enabled", "boolean", "false = plana, sobre el terreno", required=False, default=True)],
        risk=RISK_EDIT, aliases={"capa": "layer", "altura": "height", "unidad": "unit", "forma": "form", "shape": "form", "tamano": "size"})
    def style_3d(layer, height=None, unit=None, form=None, size=None, offset=None, color=None, opacity=None, enabled=True):
        from qgis.PyQt.QtGui import QColor
        from .style_tools import _color
        if not _three_d():
            raise ToolError("Esta versión de QGIS no permite cambiar el 3D de una capa desde Owen. Actualiza QGIS a la 3.42 o más nueva.")
        target = qtools.resolve_layer(layer, vector=True)
        keys = (symbol3d.KEY, symbol3d.ADVANCED_KEY)
        before = (target.renderer3D().clone() if target.renderer3D() is not None else None, [target.customProperty(k) for k in keys])
        try:
            kind = symbol3d._kind(target)
            config = symbol3d.read(target)
            config["enabled"] = enabled is not False
            if height not in (None, "") and kind in (1, 2):
                m = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*(?:m|metros|meters|metres)?\s*", str(height))
                field = next((n for n in target.fields().names() if normalize(n) == normalize(str(height))), None)
                config["extrusion"] = "plana" if kind == 2 else "base"
                config["height"] = "" if m else field or str(height)
                if m:
                    config["height_value"] = float(m[1].replace(",", "."))
                config["unit"] = unit or ("pisos" if field and S.FLOOR_FIELD.match(field) else "m")
            if form:
                key = "line" if kind == 1 else "shape"
                if kind == 2 or form not in symbol3d.OPTIONS[key]:
                    raise ToolError("«%s» no aplica a «%s». Opciones: %s." % (
                        form, target.name(), ", ".join(symbol3d.OPTIONS[key]) if kind != 2 else "los polígonos se levantan con una altura"))
                config[key] = form
            if size:
                config[("size", "line_height" if config["line"] == "muro" else "line_width", "height_value")[kind]] = float(size)
            if offset is not None:
                config["offset"] = float(offset)
            if color:
                config.update(colors="uno", color=QColor(_color(color)).name())
            if opacity is not None:
                config["opacity"] = max(0.0, min(100.0, float(opacity))) / 100
            book = scene_view.book()
            sid = book.current() if book is not None else None
            symbol3d.apply(target, config, book.scale(sid) if sid else 1.0)
        except symbol3d.Symbol3DError as exc:
            raise ToolError(str(exc)) from exc

        def undo():
            target.setRenderer3D(before[0])
            for k, old in zip(keys, before[1]):
                target.setCustomProperty(k, old) if old else target.removeCustomProperty(k)
        qtools._push_undo(tr("3D de «%s»") % target.name(), undo)
        if sid:
            book.show(sid)
            book.panel_changed(sid)
        text = tr("«%s» quedó plana sobre el terreno.") if not config["enabled"] else tr("«%s» ya se ve en 3D.")
        lines = [text % target.name()]
        if not sid:
            lines.append(tr("Todavía no hay una escena abierta. Pídeme «muéstrame este mapa en 3D»."))
        return {"message": " ".join(lines), "layers": [target.name()]}


def _three_d():
    try:
        import qgis._3d  # noqa: F401
        from qgis.core import Qgis
        return hasattr(Qgis, "Point3DShape")
    except ImportError:
        return False


def _book():
    book = scene_view.book()
    if book is None or not book.current():
        raise ToolError("Primero abre una escena 3D: pídeme «muéstrame este mapa en 3D».")
    return book
