"""Informes técnicos rastreables (v15): write_report, check_report y work_log.

`write_report` mide las capas elegidas, arma el documento con `core/report.py` y lo guarda en Word y PDF junto a un
`informe.json` con cada cifra. `check_report` vuelve a medir y dice cuáles ya no coinciden."""

import json
import os
from datetime import datetime

from qgis.core import QgsDistanceArea, QgsFeatureRequest, QgsProject, QgsRasterLayer, QgsVectorLayer

from ..core import docx, i18n, report
from ..core.text import normalize
from .registry import RISK_EDIT, RISK_READ, Param, ToolError

MAX_LAYERS = 15
MAX_FEATURES = 400000
MAX_CELLS = 60000000
MAX_CLASSES = 25


def _int(enum):
    return int(getattr(enum, "value", enum))


def _breathe():
    """QGIS sigue respondiendo (y se puede detener) mientras se mide una capa grande."""
    from qgis.PyQt.QtCore import QCoreApplication
    QCoreApplication.processEvents()


def _kind(layer):
    if isinstance(layer, QgsRasterLayer):
        return "raster"
    return {0: "point", 1: "line", 2: "polygon"}.get(_int(layer.geometryType()), "table")


def _class_field(layer):
    """(campo de clases, campo numérico) según la simbología que ya tiene la capa."""
    from qgis.core import QgsCategorizedSymbolRenderer, QgsGraduatedSymbolRenderer
    renderer = layer.renderer() if hasattr(layer, "renderer") else None
    names = layer.fields().names()
    if isinstance(renderer, QgsCategorizedSymbolRenderer):
        attr = renderer.classAttribute().strip('"')
        return (attr if attr in names else None), None
    if isinstance(renderer, QgsGraduatedSymbolRenderer):
        attr = renderer.classAttribute().strip('"')
        return None, (attr if attr in names else None)
    return None, None


def _labels(layer):
    """Valor de la clase → etiqueta de la leyenda."""
    try:
        return {str(c.value()): c.label() for c in layer.renderer().categories() if c.label()}
    except AttributeError:
        return {}


def _measure_vector(layer, info, field=None):
    from . import background
    kind = info["kind"]
    fields = layer.fields().names()
    by, value_field = _class_field(layer)
    if field:
        match = {normalize(f): f for f in fields}.get(normalize(field))
        if match:
            by, value_field = (None, match) if layer.fields().field(match).isNumeric() else (match, None)
    count = layer.featureCount()
    out = [(("count_" + kind,), "Cantidad", count, "", "Conteo de registros")] if count >= 0 else []
    if count > MAX_FEATURES:
        info["skipped"] = True
        return out, []
    da = QgsDistanceArea()
    da.setSourceCrs(layer.crs(), QgsProject.instance().transformContext())
    da.setEllipsoid(QgsProject.instance().ellipsoid() if QgsProject.instance().ellipsoid() not in ("", "NONE") else "EPSG:7030")
    wanted = [f for f in (by, value_field) if f]
    request = QgsFeatureRequest().setSubsetOfAttributes(wanted, layer.fields())
    if kind == "point":
        from .qgis_tools import _flag
        request.setFlags(_flag("NoGeometry"))
    total, classes, numbers = 0.0, {}, []
    invalid = empty = n = 0
    for feature in layer.getFeatures(request):
        n += 1
        if n % 5000 == 0:
            _breathe()
            if background.cancel_requested():
                raise ToolError("Detuve el informe: no se escribió nada.")
        size = 1.0
        if kind in ("polygon", "line"):
            geom = feature.geometry()
            if geom.isEmpty():
                empty += 1
                size = 0.0
            else:
                size = da.measureArea(geom) if kind == "polygon" else da.measureLength(geom)
                if kind == "polygon" and n <= 20000 and not geom.isGeosValid():
                    invalid += 1
            total += size
        if by:
            v = feature[by]
            key = "" if v is None or str(v) in ("", "NULL") else str(v)
            classes[key] = classes.get(key, 0.0) + size
        if value_field:
            v = feature[value_field]
            try:
                numbers.append(float(v))
            except (TypeError, ValueError):
                pass
    info.update(invalid=invalid, empty=empty)
    out = [(("count_" + kind,), "Cantidad", n, "", "Conteo de registros")]
    how = {"polygon": "Suma de áreas sobre el elipsoide", "line": "Suma de longitudes sobre el elipsoide"}
    scale = report.area if kind == "polygon" else report.length
    unit, factor = "", 1.0
    if kind in how and total > 0:
        value, unit = scale(total)
        factor = value / total
        out.append((("area" if kind == "polygon" else "length",), "Superficie total" if kind == "polygon" else "Longitud total", value,
                    unit, how[kind]))
    if numbers:
        for key, what, value in (("min", "Mínimo", min(numbers)), ("mean", "Promedio", sum(numbers) / len(numbers)), ("max", "Máximo", max(numbers))):
            out.append(((key, value_field), "%s de «%s»" % (what, value_field), value, "", "Estadística del campo, sin valores vacíos"))
    rows = []
    if by and 1 < len(classes) <= 400:
        labels, whole = _labels(layer), sum(classes.values()) or 1.0
        info["field"] = by
        for key, size in sorted(classes.items(), key=lambda kv: -kv[1])[:MAX_CLASSES]:
            name = labels.get(key) or key or "(vacío)"
            op = "Conteo por clase del campo «%s»" if not unit else "Suma por clase del campo «%s»"
            rows.append((name, ("class", by, key), size * factor if unit else int(size), unit, op % by, 100.0 * size / whole))
    return out, rows


def _measure_raster(layer, info):
    """Superficie por clase (ráster con paleta) o mínimo, promedio y máximo de la primera banda."""
    from . import background
    from .geoai_tools import _row_areas
    import numpy as np
    from osgeo import gdal
    from qgis.core import QgsPalettedRasterRenderer
    path = layer.source().split("|")[0]
    if layer.providerType() != "gdal":
        info["skipped"] = True
        return [], []
    ds = gdal.Open(path)
    if ds is None or ds.RasterXSize * ds.RasterYSize > MAX_CELLS:
        info["skipped"] = True
        return [], []
    x, y = layer.rasterUnitsPerPixelX(), layer.rasterUnitsPerPixelY()
    info["resolution"] = "%g × %g °" % (round(x, 6), round(y, 6)) if layer.crs().isGeographic() else "%g × %g m" % (round(x, 2), round(y, 2))
    renderer = layer.renderer()
    paletted = isinstance(renderer, QgsPalettedRasterRenderer)
    band_no = (renderer.inputBand() if hasattr(renderer, "inputBand") else renderer.band()) if paletted else 1
    band = ds.GetRasterBand(max(1, band_no))
    nodata = band.GetNoDataValue()
    if layer.crs().isValid():
        areas = np.asarray(_row_areas(ds.GetGeoTransform(), layer.crs().toWkt(), ds.RasterYSize), dtype="float64")
        areas = np.broadcast_to(areas.ravel() if areas.ndim else areas, (ds.RasterYSize,))
    else:
        areas = np.zeros(ds.RasterYSize)
    labels = {int(c.value): c.label for c in renderer.classes()} if paletted else {}
    classes, total, n = {}, 0.0, 0
    low, high = None, None
    step = 256
    for top in range(0, ds.RasterYSize, step):
        rows = min(step, ds.RasterYSize - top)
        block = band.ReadAsArray(0, top, ds.RasterXSize, rows)
        ok = np.isfinite(block) if block.dtype.kind == "f" else np.ones(block.shape, bool)
        if nodata is not None:
            ok &= block != nodata
        if paletted:
            for i in range(rows):
                values, counts = np.unique(block[i][ok[i]], return_counts=True)
                for v, c in zip(values.tolist(), counts.tolist()):
                    classes[int(v)] = classes.get(int(v), 0.0) + c * float(areas[top + i])
        elif ok.any():
            good = block[ok].astype("float64")
            total, n = total + float(good.sum()), n + good.size
            low = float(good.min()) if low is None else min(low, float(good.min()))
            high = float(good.max()) if high is None else max(high, float(good.max()))
        _breathe()
        if background.cancel_requested():
            raise ToolError("Detuve el informe: no se escribió nada.")
    if paletted:
        classes = {v: a for v, a in classes.items() if v in labels}
        whole = sum(classes.values())
        if not whole:
            return [], []
        value, unit = report.area(whole)
        factor = value / whole
        rows = [(labels[v] or str(v), ("class", "banda", str(v)), a * factor, unit, "Celdas de la clase por su superficie", 100.0 * a / whole)
                for v, a in sorted(classes.items(), key=lambda kv: -kv[1])[:MAX_CLASSES]]
        return [(("area",), "Superficie total", value, unit, "Celdas con dato por su superficie")], rows
    if not n:
        return [], []
    how = "Estadística de la primera banda, sin celdas vacías"
    return [(("rmin",), "Mínimo", low, "", how), (("rmean",), "Promedio", total / n, "", how), (("rmax",), "Máximo", high, "", how)], []


def measure(layer, info, field=None):
    """[(clave, qué es, valor, unidad, operación)], [(clase, clave, valor, unidad, operación, porcentaje)]"""
    if isinstance(layer, QgsRasterLayer):
        return _measure_raster(layer, info)
    return _measure_vector(layer, info, field)


def _license_of(layer):
    """Licencia que consta en el catálogo mundial (v14), si está instalado, o la que se conoce de la fuente."""
    low = layer.source().replace("\\", "/").lower()
    if "/osm_owen/" in low or "openstreetmap" in low:
        return "ODbL"
    if "/mundo_datos/" in low:
        try:
            from ..core import world_catalog
            key = low.split("/mundo_datos/", 1)[1].split("/", 1)[0]
            found = next((e for e in world_catalog.catalog() if key in (e.get("source"), e["id"])), None)
            return found["license"] if found else None
        except (ImportError, AttributeError, KeyError):
            return None
    if "/inegi_" in low or "/conabio/" in low or "/sgm_cartas/" in low or "/smn_estaciones/" in low:
        return "libre uso con cita"
    return None


def _describe(layer, folder):
    from ..core import map_review
    source = map_review.guess_sources([{"name": layer.name(), "source": layer.source(), "provider": layer.providerType()}], folder)
    path = layer.source().split("|")[0]
    if path.startswith("file:"):
        from qgis.PyQt.QtCore import QUrl
        path = QUrl(path).toLocalFile()
    stamp = None
    try:
        if os.path.isfile(path):
            stamp = datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d")
    except OSError:
        pass
    vector = isinstance(layer, QgsVectorLayer)
    crs = layer.crs()
    return {"id": layer.id(), "name": layer.name(), "kind": _kind(layer), "crs": (crs.authid() or crs.description()) if crs.isValid() else "",
            "source": "; ".join(source), "license": _license_of(layer), "stamp": stamp, "temporary": bool(layer.isTemporary()),
            "filter": bool(vector and layer.subsetString()), "editing": bool(vector and layer.isEditable() and layer.isModified())}


def _is_background(layer):
    """Mapas base y servicios de imágenes: aparecen en la figura, no se miden."""
    return layer.providerType() in ("wms", "xyz", "wmts", "arcgismapserver", "vectortile", "virtualraster_online") or not hasattr(layer, "crs") \
        or not isinstance(layer, (QgsVectorLayer, QgsRasterLayer))


def _pick_layers(qtools, wanted):
    from .qgis_tools import own_layers
    if wanted:
        out = []
        for ref in wanted[:MAX_LAYERS + 1]:
            layer = qtools.resolve_layer(ref)
            if layer not in out:
                out.append(layer)
    else:
        root = QgsProject.instance().layerTreeRoot()
        mine = {l.id() for l in own_layers()}
        out = [l for l in root.layerOrder() if l.id() in mine and not _is_background(l)
               and root.findLayer(l.id()) is not None and root.findLayer(l.id()).isVisible()]
    out = [l for l in out if l.isValid() and not _is_background(l)]
    if not out:
        raise ToolError("No hay capas visibles que medir. Enciende las que van en el informe o dime sus nombres.")
    if len(out) > MAX_LAYERS:
        raise ToolError("Son %d capas y el informe admite %d. Dime cuáles van." % (len(out), MAX_LAYERS))
    return out


def _canvas_image(qtools, path):
    """Imagen de lo que se ve en el mapa, con una barra de escala. (ancho, alto) o None."""
    from qgis.core import QgsMapRendererParallelJob, QgsMapSettings
    from qgis.PyQt.QtCore import QEventLoop, QRectF, QSize, Qt, QTimer
    from qgis.PyQt.QtGui import QColor, QFont, QPainter
    canvas = qtools.iface.mapCanvas()
    base = canvas.mapSettings()
    layers = base.layers() or canvas.layers()
    if not layers or canvas.extent().isEmpty():
        return None
    settings = QgsMapSettings()
    settings.setLayers(layers)
    settings.setDestinationCrs(base.destinationCrs())
    settings.setTransformContext(QgsProject.instance().transformContext())
    settings.setExtent(canvas.extent())
    settings.setOutputSize(QSize(1500, 950))
    settings.setOutputDpi(150)
    settings.setBackgroundColor(QColor("white"))
    job = QgsMapRendererParallelJob(settings)
    loop = QEventLoop()
    job.finished.connect(loop.quit)
    QTimer.singleShot(40000, loop.quit)            # un mapa base sin red no debe detener el informe
    job.start()
    getattr(loop, "exec", None)() if hasattr(loop, "exec") else loop.exec_()
    if job.isActive():
        job.cancelWithoutBlocking()
        return None
    image = job.renderedImage()
    da = QgsDistanceArea()
    da.setSourceCrs(settings.destinationCrs(), QgsProject.instance().transformContext())
    da.setEllipsoid("EPSG:7030")
    ext = settings.visibleExtent()
    from qgis.core import QgsPointXY
    y = ext.center().y()
    width_m = da.convertLengthMeasurement(da.measureLine(QgsPointXY(ext.xMinimum(), y), QgsPointXY(ext.xMaximum(), y)),
                                          _meters()) if settings.destinationCrs().isValid() else 0
    if width_m > 0:
        per_px = width_m / image.width()
        rough = per_px * 320
        power = 10 ** (len(str(int(rough))) - 1) if rough >= 1 else 1
        nice = max(v * power for v in (1, 2, 5) if v * power <= max(rough, 1))
        bar = nice / per_px
        painter = QPainter(image)
        painter.fillRect(QRectF(24, image.height() - 84, bar + 40, 62), QColor(255, 255, 255, 225))
        painter.fillRect(QRectF(44, image.height() - 42, bar, 8), QColor("#222524"))
        painter.setPen(QColor("#222524"))
        font = QFont("Arial")
        font.setPixelSize(22)
        painter.setFont(font)
        painter.drawText(QRectF(24, image.height() - 80, bar + 40, 34), getattr(Qt, "AlignmentFlag", Qt).AlignCenter,
                         "%g km" % (nice / 1000.0) if nice >= 1000 else "%g m" % nice)
        painter.end()
    image.save(path, "PNG")
    return image.width(), image.height()


def _meters():
    try:
        from qgis.core import Qgis
        return Qgis.DistanceUnit.Meters
    except (ImportError, AttributeError):
        from qgis.core import QgsUnitTypes
        return QgsUnitTypes.DistanceMeters


def _images(qtools, folder, layouts, lang):
    """Figuras: los layouts elegidos (o los primeros tres del proyecto); sin layouts, la vista del mapa."""
    from qgis.core import QgsLayoutExporter
    manager = QgsProject.instance().layoutManager()
    chosen = manager.printLayouts()
    if layouts:
        by_name = {normalize(l.name()): l for l in chosen}
        missing = [n for n in layouts if normalize(n) not in by_name]
        if missing:
            raise ToolError("No encuentro el layout '%s'. Hay: %s." % (missing[0], ", ".join(l.name() for l in chosen) or "ninguno"))
        chosen = [by_name[normalize(n)] for n in layouts]
    out = []
    for i, layout in enumerate(chosen[:3], 1):
        path = os.path.join(folder, "figura_%d.png" % i)
        image = QgsLayoutExporter(layout).renderPageToImage(0, dpi=170)
        if not image.isNull() and image.save(path, "PNG"):
            out.append((path, image.width(), image.height(), layout.name()))
    if not out:
        path = os.path.join(folder, "figura_1.png")
        size = _canvas_image(qtools, path)
        if size:
            out.append((path, size[0], size[1], i18n.tr("Vista del mapa", lang)))
    return out


def _zone(qtools, lang):
    from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform
    canvas = qtools.iface.mapCanvas()
    crs, ext = canvas.mapSettings().destinationCrs(), canvas.extent()
    if ext.isEmpty() or not crs.isValid():
        return ""
    try:
        box = QgsCoordinateTransform(crs, QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance()).transformBoundingBox(ext)
    except Exception:  # noqa: BLE001 - vista fuera del SRC
        return ""
    return i18n.tr("El mapa abarca de %.4f a %.4f de longitud y de %.4f a %.4f de latitud (WGS 84). El proyecto usa %s.", lang) % (
        box.xMinimum(), box.xMaximum(), box.yMinimum(), box.yMaximum(), crs.authid() or crs.description())


def _root():
    """`Informes` junto al proyecto; si no se ha guardado, en la carpeta de descargas."""
    home = QgsProject.instance().homePath()
    if not home or not os.path.isdir(home) or not os.access(home, os.W_OK):
        from .source_tools import ask_download_dir
        home = ask_download_dir()
        if not home:
            raise ToolError("Guarda el proyecto o elige la carpeta de descargas para saber dónde dejar el informe.")
    return os.path.join(home, "Informes")


def _new_folder(title):
    root, base = _root(), "%s_%s" % (report.slug(title), datetime.now().strftime("%Y-%m-%d"))
    path, i = os.path.join(root, base), 2
    while os.path.exists(path):
        path, i = os.path.join(root, "%s_%d" % (base, i)), i + 1
    os.makedirs(path)
    return path


def _last_report(path=None):
    """(ruta del informe.json, contenido) del informe indicado o del más reciente."""
    if path:
        path = path if path.lower().endswith(".json") else os.path.join(path if os.path.isdir(path) else os.path.dirname(path), "informe.json")
        files = [path] if os.path.isfile(path) else []
    else:
        root = _root()
        files = [os.path.join(root, d, "informe.json") for d in (os.listdir(root) if os.path.isdir(root) else [])]
        files = sorted((f for f in files if os.path.isfile(f)), key=os.path.getmtime)
    if not files:
        raise ToolError("No encontré un informe de Owen. Pide primero «haz un informe de este proyecto».")
    try:
        with open(files[-1], encoding="utf-8") as fh:
            data = json.load(fh)
        assert isinstance(data["figures"], list) and isinstance(data["options"], dict)
    except (OSError, ValueError, KeyError, TypeError, AssertionError):
        raise ToolError("El archivo informe.json está dañado: %s" % files[-1])
    return files[-1], data


def _step_name(tool, lang):
    from ..ui.chat_view import step_title
    return i18n.translate_text(step_title(tool, {}), lang)


def register(qtools):
    reg = qtools.registry

    @reg.tool("write_report",
              "Informe técnico del proyecto en Word (editable) y PDF: objetivo, datos y fuentes, metodología (las operaciones que hizo "
              "Owen), mapa, resultados con superficies, longitudes y conteos por clase, límites, conclusiones y referencias. Cada cifra "
              "lleva una clave que dice de qué capa salió, cómo y cuándo. Lo que falta queda marcado como pendiente; no lo inventes. "
              "update=true rehace el último informe con los datos de ahora.",
              [Param("title", "string", "título", required=False),
               Param("layers", "array", "capas que se miden (vacío = las visibles)", required=False),
               Param("author", "string", "quién lo elabora", required=False),
               Param("objective", "string", "objetivo, con las palabras del usuario", required=False),
               Param("conclusions", "string", "conclusiones que dictó el usuario", required=False),
               Param("notes", "string", "observaciones que dictó el usuario", required=False),
               Param("layouts", "array", "layouts que van como figuras (vacío = los del proyecto)", required=False),
               Param("field", "string", "campo para desglosar por clase", required=False),
               Param("format", "string", "archivo", required=False, default="ambos", enum=["ambos", "word", "pdf"]),
               Param("update", "boolean", "rehacer el último informe", required=False, default=False)],
              risk=RISK_EDIT, aliases={"titulo": "title", "capas": "layers", "layer": "layers", "autor": "author", "objetivo": "objective",
                                       "conclusiones": "conclusions", "notas": "notes", "layout": "layouts", "formato": "format",
                                       "actualizar": "update"})
    def write_report(title=None, layers=None, author=None, objective=None, conclusions=None, notes=None, layouts=None, field=None,
                     format="ambos", update=False):  # noqa: A002
        from ..core import settings, teach
        lang = teach.LANG[0] or i18n.lang()
        options = {"title": title, "layers": layers, "author": author, "objective": objective, "conclusions": conclusions, "notes": notes,
                   "layouts": layouts, "field": field, "format": format}
        if update:
            _path, old = _last_report()
            options = {k: options[k] if options.get(k) not in (None, "", []) and not (k == "format" and format == "ambos") else old["options"].get(k)
                       for k in options}
            present = QgsProject.instance().mapLayers()
            refs = [i for i in old.get("layer_ids", []) if i in present]
            if not layers:
                options["layers"] = refs or None
        chosen = _pick_layers(qtools, options["layers"])
        project = QgsProject.instance()
        name = os.path.splitext(os.path.basename(project.fileName()))[0]
        options["title"] = options["title"] or project.title() or i18n.tr("Informe técnico", lang) + (" · " + name if name else "")
        try:
            download = settings.download_dir()
        except Exception:  # noqa: BLE001
            download = None
        figures, tables, described = report.Figures(), {}, []
        for layer in chosen:
            info = _describe(layer, download)
            now = datetime.now().isoformat(timespec="seconds")
            single, rows = measure(layer, info, options["field"])
            for key, what, value, unit, how in single:
                figures.add(layer.name(), layer.id(), what, value, unit, how, now, list(key))
            tables[layer.id()] = [(label, figures.add(layer.name(), layer.id(), "Clase «%s»" % label, value, unit, how, now, list(key)), pct)
                                  for label, key, value, unit, how, pct in rows]
            described.append(info)
        folder = _new_folder(options["title"])
        images = _images(qtools, folder, options["layouts"], lang)
        from ..core.map_review import guess_sources
        base = [l for l in project.mapLayers().values() if _is_background(l) and project.layerTreeRoot().findLayer(l.id()) is not None
                and project.layerTreeRoot().findLayer(l.id()).isVisible()]
        sources = guess_sources([{"name": l.name(), "source": l.source(), "provider": l.providerType()} for l in chosen + base], download)
        today = datetime.now().strftime("%Y-%m-%d")
        sources = [i18n.tr("%s. Consultado en el proyecto el %s.", lang) % (s.rstrip("."), today) for s in sources]
        data = dict(options, date=today, project=name, zone=_zone(qtools, lang), ellipsoid=project.ellipsoid(), layers=described,
                    figures=figures.items, tables=tables, images=images, log=qtools.worklog.rows(qtools.project_key())[-60:], sources=sources)
        blocks, pending = report.build(data, lang, lambda tool: _step_name(tool, lang))
        paths = []
        if options["format"] != "pdf":
            paths.append(docx.write_docx(os.path.join(folder, "informe.docx"), blocks, options["title"], options["author"] or "", lang,
                                         i18n.tr("Página", lang)))
        if options["format"] != "word":
            from .practice_tools import _pdf
            pdf = os.path.join(folder, "informe.pdf")
            if _pdf(docx.to_html(blocks), pdf):
                paths.append(pdf)
            elif not paths:
                raise ToolError("No pude escribir el PDF. Pide el informe en Word.")
        with open(os.path.join(folder, "informe.json"), "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "date": datetime.now().isoformat(timespec="seconds"), "options": options, "layer_ids": [l.id() for l in chosen],
                       "figures": figures.items, "pending": pending}, fh, ensure_ascii=False, indent=1)
        msg = "Escribí el informe «%s» con %d cifras rastreables de %d capas: %s." % (options["title"], len(figures.items), len(chosen), folder)
        if pending:
            msg += "\nTe toca completar %d puntos marcados en amarillo:\n%s" % (len(pending), "\n".join("- " + p for p in pending))
        return {"message": msg, "paths": paths, "path": paths[0], "folder": folder, "figures": len(figures.items), "pending": pending}

    @reg.tool("check_report",
              "Revisa un informe de Owen: vuelve a medir sus capas y dice qué cifras ya no coinciden con los datos de ahora. Sin ruta "
              "revisa el más reciente.",
              [Param("path", "string", "carpeta o archivo del informe", required=False)], risk=RISK_READ,
              aliases={"informe": "path", "report": "path"})
    def check_report(path=None):
        file, data = _last_report(path)
        project, now, gone = QgsProject.instance(), {}, []
        ids = list(dict.fromkeys(f["layer_id"] for f in data["figures"]))
        for lid in ids:
            name = next(f["layer"] for f in data["figures"] if f["layer_id"] == lid)
            layer = project.mapLayer(lid)
            if layer is None:
                same = [l for l in project.mapLayers().values() if l.name() == name]
                layer = same[0] if len(same) == 1 else None
            if layer is None or not layer.isValid():
                gone.append(name)
                continue
            single, rows = measure(layer, {"kind": _kind(layer)}, data["options"].get("field"))
            units = {json.dumps(f["key"], ensure_ascii=False): f["unit"] for f in data["figures"] if f["layer_id"] == lid}
            for key, value, unit in [(r[0], r[2], r[3]) for r in single] + [(r[1], r[2], r[3]) for r in rows]:
                key = json.dumps(list(key), ensure_ascii=False)
                now[(lid, key)] = _to_unit(value, unit, units.get(key, unit))
        changed = [(f, v) for f, v in report.compare(data["figures"], now) if f["layer"] not in gone]
        total = len(data["figures"])
        head = "Revisé el informe «%s» del %s." % (data["options"].get("title"), str(data.get("date"))[:10])
        if not changed and not gone:
            return {"message": head + " Sus %d cifras coinciden con los datos de ahora." % total, "path": file, "changed": 0}
        lines = []
        if changed:
            lines.append("Ya no coinciden %d de %d cifras:" % (len(changed), total))
            lines += ["- %s, «%s», %s: decía %s, ahora %s" % (f["id"], f["layer"], f["what"], report.number(f["value"], f["unit"]),
                                                              report.number(v, f["unit"])) for f, v in changed[:15]]
        if gone:
            lines.append("No pude revisar estas capas porque ya no están en el proyecto: %s." % ", ".join(gone))
        if changed:
            lines.append("Dime «actualiza el informe» y lo hago de nuevo con los datos de ahora.")
        return {"message": "\n".join([head] + lines), "path": file, "changed": len(changed), "missing": gone}

    @reg.tool("work_log",
              "Bitácora del proyecto: qué operaciones ha hecho Owen, cuándo y qué capas salieron. Con layer dice cómo se obtuvo esa capa.",
              [Param("layer", "string", "capa cuyo origen se quiere saber", required=False)], risk=RISK_READ, aliases={"capa": "layer"})
    def work_log(layer=None):
        from ..core import worklog
        rows = qtools.worklog.rows(qtools.project_key())
        if layer:
            name = qtools.resolve_layer(layer).name()
            rows = worklog.lineage(rows, name)
            if not rows:
                return {"message": "No tengo registrado cómo se hizo «%s»: la agregaste a mano o es anterior a la bitácora." % name}
            head = "Así se obtuvo «%s»:" % name
        elif not rows:
            return {"message": "Todavía no hay operaciones de Owen en este proyecto."}
        else:
            head = "Operaciones de Owen en este proyecto: %d." % len(rows)
            head += " Estas son las últimas %d:" % min(len(rows), 25) if len(rows) > 25 else ""
        lines = []
        for r in rows[-25:]:
            text = "- %s · %s" % (r["when"].replace("T", " ")[:16], _step_name(r["tool"], "es"))
            args = worklog.describe_args(r.get("args"))
            lines.append(text + (" (%s)" % args if args else "") + (" → %s" % ", ".join(r["layers"]) if r.get("layers") else ""))
        return {"message": "\n".join([head] + lines), "count": len(rows)}

    @reg.tool("clear_work_log", "Borra la bitácora de este proyecto (no toca capas ni archivos).", [], risk=RISK_EDIT)
    def clear_work_log():
        qtools.worklog.clear(qtools.project_key())
        return {"message": "Borré la bitácora de este proyecto. Las capas y los archivos siguen igual."}

    return reg


_FACTOR = {"m²": 1.0, "ha": 1e4, "km²": 1e6, "m": 1.0, "km": 1000.0}


def _to_unit(value, unit, wanted):
    """La superficie puede haber cambiado de ha a km²: se compara en la unidad del informe."""
    if unit == wanted or unit not in _FACTOR or wanted not in _FACTOR:
        return value
    return value * _FACTOR[unit] / _FACTOR[wanted]
