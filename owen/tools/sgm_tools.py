"""Fuente de datos SGM: cartas geológico-mineras del Servicio Geológico Mexicano.

- download_sgm_charts: baja por clave (o las que caen en un polígono) el PDF geológico-minero a
  «<descargas>/SGM_Cartas/<CLAVE>» y, si se pide (por omisión sí), lo vectoriza con import_map_pdf en esa misma
  carpeta: contactos (unidades), estructuras y la carta georreferenciada de fondo, en un grupo «SGM · <CLAVE>».
- show_sgm_index: pone en el mapa el índice de cartas del SGM (1:50 000 o 1:250 000) con las descargadas rellenas.
- sgm_charts_for_area / list_sgm_downloads: sólo informan.
"""

import os
import time

from .registry import Param, ToolError

INDEX_PROP = "owen/sgm_index"


def _root():
    from .source_tools import ask_download_dir
    root = ask_download_dir()
    if not root:
        raise ToolError("No descargué nada: falta elegir la carpeta de descargas.")
    return os.path.normpath(root)


# ------------------------------------------------------------------------------------------ índice
def write_index(root, scale=50000):
    """GPKG del índice (EPSG:4326) en «SGM_Cartas»: capa por escala con clave, nombre, id, descargada."""
    from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransformContext, QgsFeature, QgsField,
                           QgsFields, QgsGeometry, QgsRectangle, QgsVectorFileWriter, QgsWkbTypes)
    from ..core import sgm
    try:
        from qgis.PyQt.QtCore import QMetaType
        S, I = QMetaType.Type.QString, QMetaType.Type.Int
    except (ImportError, AttributeError):
        from qgis.PyQt.QtCore import QVariant
        S, I = QVariant.String, QVariant.Int
    folder = os.path.join(root, sgm.FOLDER)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "indice_cartas_sgm.gpkg")
    layer = "cartas_%dk" % (scale // 1000)
    fields = QgsFields()
    for name, kind in (("clave", S), ("nombre", S), ("escala", S), ("id_sgm", I), ("descargada", I)):
        fields.append(QgsField(name, kind))
    opt = QgsVectorFileWriter.SaveVectorOptions()
    opt.driverName = "GPKG"
    opt.layerName = layer
    opt.actionOnExistingFile = (QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer
                                if hasattr(QgsVectorFileWriter, "ActionOnExistingFile") else
                                QgsVectorFileWriter.CreateOrOverwriteLayer) if os.path.isfile(path) else \
        (QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteFile
         if hasattr(QgsVectorFileWriter, "ActionOnExistingFile") else QgsVectorFileWriter.CreateOrOverwriteFile)
    try:
        poly = QgsWkbTypes.Type.Polygon
    except AttributeError:
        poly = QgsWkbTypes.Polygon
    w = QgsVectorFileWriter.create(path, fields, poly, QgsCoordinateReferenceSystem("EPSG:4326"),
                                   QgsCoordinateTransformContext(), opt)
    if w.hasError():
        raise ToolError("No pude escribir el índice del SGM: %s" % w.errorMessage())
    done = {d["clave"] for d in sgm.downloaded(root)}
    for r in sorted(sgm.index().values(), key=lambda r: r["clave"]):
        if r["escala"] != scale or not r["bbox"]:
            continue
        f = QgsFeature(fields)
        f.setAttributes([r["clave"], r["nombre"], sgm.scale_label(r), r["id"], 1 if r["clave"] in done else 0])
        f.setGeometry(QgsGeometry.fromRect(QgsRectangle(*r["bbox"])))
        w.addFeature(f)
    del w
    return path, layer


def style_index(lyr):
    from qgis.core import (QgsFillSymbol, QgsPalLayerSettings, QgsRuleBasedRenderer, QgsTextBufferSettings,
                           QgsTextFormat, QgsVectorLayerSimpleLabeling)
    from qgis.PyQt.QtGui import QColor
    root = QgsRuleBasedRenderer.Rule(None)
    for label, expr, props in (
            ("Descargada", "\"descargada\" = 1", {"color": "123,31,58,90", "outline_color": "123,31,58,255",
                                                   "outline_width": "0.5"}),
            ("Disponible en el SGM", "\"descargada\" = 0", {"color": "0,0,0,0", "outline_color": "123,31,58,200",
                                                            "outline_width": "0.2"})):
        rule = QgsRuleBasedRenderer.Rule(QgsFillSymbol.createSimple(props), 0, 0, expr, label)
        root.appendChild(rule)
    lyr.setRenderer(QgsRuleBasedRenderer(root))
    pal = QgsPalLayerSettings()
    pal.fieldName = "clave"
    fmt = QgsTextFormat()
    fmt.setSize(7)
    fmt.setColor(QColor("#7b1f3a"))
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setSize(0.7)
    buf.setColor(QColor("white"))
    fmt.setBuffer(buf)
    pal.setFormat(fmt)
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    lyr.setLabelsEnabled(True)


def find_index_layers():
    from qgis.core import QgsProject
    return [l for l in QgsProject.instance().mapLayers().values() if l.customProperty(INDEX_PROP)]


def refresh_index(root):
    """Vuelve a pintar el índice del mapa (las descargadas rellenas) si está cargado. Cambia el atributo en la capa
    abierta en vez de reescribir el GPKG (en Windows un GPKG abierto no se puede reescribir)."""
    from ..core import sgm
    done = {d["clave"] for d in sgm.downloaded(root)}
    for lyr in find_index_layers():
        idx = lyr.fields().indexOf("descargada")
        if idx < 0:
            continue
        changes = {f.id(): {idx: 1 if f["clave"] in done else 0} for f in lyr.getFeatures()
                   if int(f["descargada"] or 0) != (1 if f["clave"] in done else 0)}
        if changes:
            lyr.dataProvider().changeAttributeValues(changes)
            lyr.triggerRepaint()


def show_index(root, scale=50000, zoom=False):
    from qgis.core import QgsProject, QgsVectorLayer
    from ..core import sgm
    for lyr in find_index_layers():
        if int(lyr.customProperty(INDEX_PROP) or 0) == scale:
            QgsProject.instance().removeMapLayer(lyr.id())   # libera el GPKG antes de reescribirlo
    path, layer = write_index(root, scale)
    lyr = QgsVectorLayer("%s|layername=%s" % (path, layer), "Índice de cartas geológicas SGM %s" % (
        "1:50 000" if scale == 50000 else "1:250 000"), "ogr")
    if not lyr.isValid():
        raise ToolError("No pude abrir el índice del SGM (%s)." % path)
    style_index(lyr)
    lyr.setCustomProperty(INDEX_PROP, scale)
    QgsProject.instance().addMapLayer(lyr)
    done = sum(1 for f in lyr.getFeatures() if f["descargada"])
    if zoom:
        from qgis.utils import iface
        if iface is not None:
            from qgis.core import QgsCoordinateTransform
            ext = QgsCoordinateTransform(lyr.crs(), iface.mapCanvas().mapSettings().destinationCrs(),
                                         QgsProject.instance()).transformBoundingBox(lyr.extent())
            iface.mapCanvas().setExtent(ext)
            iface.mapCanvas().refresh()
    return {"message": "Puse en el mapa el índice de cartas geológico-mineras del SGM %s: %d cartas disponibles en "
                       "PDF%s. Pídeme «descarga la carta geológica <clave>» o «…las que caen en ese polígono»." % (
                           "1:50 000" if scale == 50000 else "1:250 000", lyr.featureCount(),
                           (", %d ya descargadas (rellenas)" % done) if done else ""),
            "layers": [lyr.id()], "count": lyr.featureCount(), "index_date": sgm.index_date()}


def charts_in_area(area_layer, scale=50000):
    """Cartas del SGM que se cruzan con el polígono (sus entidades seleccionadas o todas); ignora las que sólo
    comparten el borde."""
    from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsProject,
                           QgsRectangle)
    from ..core import sgm
    if area_layer.customProperty(INDEX_PROP) or (area_layer.fields().indexOf("id_sgm") >= 0 and
                                                 area_layer.fields().indexOf("clave") >= 0):
        # el propio índice del SGM: sus cartas seleccionadas
        if not area_layer.selectedFeatureCount():
            raise ToolError("Selecciona en el índice del SGM las cartas que quieres (o dime sus claves).")
        return sorted(filter(None, (sgm.lookup(f["clave"]) for f in area_layer.selectedFeatures())),
                      key=lambda r: r["clave"])
    feats = list(area_layer.selectedFeatures()) if area_layer.selectedFeatureCount() else \
        list(area_layer.getFeatures())
    geoms = [QgsGeometry(f.geometry()) for f in feats if f.hasGeometry()]
    if not geoms:
        return []
    xf = QgsCoordinateTransform(area_layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance())
    for g in geoms:
        g.transform(xf)
    whole = QgsGeometry.unaryUnion(geoms)
    b = whole.boundingBox()
    out = []
    for r in sgm.in_bbox(b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum(), scale):
        cell = QgsGeometry.fromRect(QgsRectangle(*r["bbox"]))
        inter = cell.intersection(whole)
        if inter and not inter.isEmpty() and (inter.area() > 1e-7 or inter.length() > 1e-3 and
                                              whole.type() != 2):
            out.append(r)
    out.sort(key=lambda r: r["clave"])
    return out


# --------------------------------------------------------------------------------------- descarga
def _download(rows, root, notify=None, cancelled=None):
    """Baja los PDF en otro hilo (sin congelar QGIS)."""
    from ..core import sgm
    from .source_tools import _in_thread
    results, errors = [], []
    for i, row in enumerate(rows):
        if cancelled and cancelled():
            break
        base = 100.0 * i / max(len(rows), 1)
        span = 100.0 / max(len(rows), 1)

        def prog(got, total, base=base, span=span, row=row):
            if notify:
                pct = base + span * (got / float(total) if total else 0.5)
                notify(pct * 0.4, "Bajo del SGM la carta %s (%.1f MB)…" % (row["clave"], got / 1048576.0))
        if notify:
            notify(base * 0.4, "Bajo del SGM la carta %s — %s…" % (row["clave"], row["nombre"]))
        try:
            results.append(_in_thread(lambda row=row: sgm.download_chart(row, root, progress=prog,
                                                                        cancelled=cancelled)))
        except sgm.Cancelled:
            break
        except (sgm.SgmError, OSError) as exc:
            errors.append((row["clave"], str(exc)))
    return results, errors


def register(qtools):
    reg = qtools.registry

    def _rows(codes):
        from ..core import sgm
        if isinstance(codes, str):
            codes = sgm.codes_in(codes) or [codes]
        rows, unknown = [], []
        for c in codes or []:
            r = sgm.lookup(c)
            if r and r not in rows:
                rows.append(r)
            elif not r:
                unknown.append(str(c))
        return rows, unknown

    def _scale(scale):
        s = str(scale or "50000").replace(" ", "").replace(",", "").replace("1:", "")
        return 250000 if s.startswith("250") else 50000

    @reg.tool("download_sgm_charts",
              "Descarga del Servicio Geológico Mexicano (SGM) la carta geológico-minera en PDF por su clave "
              "(1:50 000 como G14-A61 o 1:250 000 como G14-8), o las que caen en un polígono, a «SGM_Cartas/<CLAVE>» "
              "en la carpeta de descargas con un LEEME (ligas a la página de la carta y a sus otros productos: "
              "geofísica, geoquímica, informe). Por omisión también la vectoriza como import_map_pdf: contactos "
              "(polígonos de las unidades con clave, descripción y edad), estructuras (fallas, fracturas, pliegues), "
              "datos estructurales (rumbos y echados de la carta y de sus informes, con su bibliografía), zonas de alteración "
              "y la carta georreferenciada de fondo, en ITRF2008, en un grupo «SGM · <CLAVE>».",
              [Param("codes", "array", "claves de carta del SGM, p. ej. [\"G14-A61\"]", required=False),
               Param("area", "string", "capa de polígonos: baja las cartas que caen en ella (sus entidades "
                                      "seleccionadas o todas)", required=False),
               Param("vectorize", "boolean", "vectorizar (contactos, estructuras y fondo); si es falso sólo baja "
                                            "el PDF", required=False, default=True),
               Param("scale", "string", "escala de las cartas por área: 50000 (por omisión) o 250000",
                     required=False),
               Param("reports", "boolean", "leer también los informes en PDF de la carta para sacar sus rumbos y "
                                         "echados", required=False, default=True),
               Param("data_from", "string", "de dónde salen los datos estructurales: informe (por omisión: las tablas "
                     "del PDF; los símbolos de la carta sólo si no hay), carta o ambos", required=False,
                     default="informe"),
               Param("labels", "boolean", "mostrar las claves de las unidades como etiqueta (vienen apagadas)",
                     required=False, default=False)],
              risk="read",
              aliases={"claves": "codes", "clave": "codes", "cartas": "codes", "carta": "codes", "code": "codes",
                       "charts": "codes", "poligono": "area", "polygon": "area", "layer": "area", "capa": "area",
                       "vectorizar": "vectorize", "importar": "vectorize", "escala": "scale",
                       "etiquetas": "labels", "informes": "reports",
                       "datos_de": "data_from", "fuente": "data_from"})
    def download_sgm_charts(codes=None, area=None, vectorize=True, scale=None, labels=False, reports=True,
                            data_from="informe"):
        from qgis.core import QgsProject
        from ..core import pdfmap, sgm, sgm_datos
        from .source_tools import _in_thread
        from . import background
        vectorize = str(vectorize).lower() not in ("false", "0", "no")
        reports = str(reports).lower() not in ("false", "0", "no")
        data_from = {"c": "carta", "a": "ambos", "b": "ambos", "t": "ambos"}.get(
            str(data_from or "informe").strip().lower()[:1], "informe")
        rows, unknown = _rows(codes)
        where = ""
        if area and not rows:
            lyr = qtools.resolve_layer(area, vector=True)
            rows = charts_in_area(lyr, _scale(scale))
            where = lyr.name()
            if not rows:
                raise ToolError("Ninguna carta geológica del SGM %s cae en «%s»." % (
                    "1:50 000" if _scale(scale) == 50000 else "1:250 000", lyr.name()))
        if not rows:
            if unknown:
                raise ToolError("El SGM no tiene en PDF la carta %s (o la clave está mal escrita). Pídeme «muestra "
                                "el índice de cartas geológicas» para ver cuáles hay." % ", ".join(unknown))
            raise ToolError("Dime la clave de la carta geológica (p. ej. G14-A61 o G14-8) o un polígono para bajar "
                            "las que caen en él.")
        if len(rows) > sgm.MAX_CHARTS:
            raise ToolError("Son %d cartas; bájalas de %d en %d como máximo (selecciona una parte del área)." % (
                len(rows), sgm.MAX_CHARTS, sgm.MAX_CHARTS))
        root = _root()
        t0 = time.time()
        results, errors = _download(rows, root, notify=background._notify, cancelled=background.cancel_requested)
        lines = []
        if where:
            lines += ["En «%s» caen %d carta(s) geológicas del SGM." % (where, len(rows)), ""]
        made = []
        imp = reg.get("import_map_pdf").func if vectorize else None
        for k, res in enumerate(results):
            row = res["row"]
            lines.append("**%s — %s** (%s, SGM)" % (row["clave"], row["nombre"], sgm.scale_label(row)))
            lines.append("- PDF: %s%s" % (res["pdf"], " (ya estaba descargado)" if res["reused"] else
                                          " (%.1f MB)" % res["mb"]))
            if imp:
                if background.cancel_requested():
                    lines.append("- Detenido antes de vectorizarla.")
                    continue
                told = {"rows": [], "reports": [], "counts": {}, "errors": [], "scanned": [], "missing": [], "ocr": 0}
                can_ocr = pdfmap.ocr_backend() is not None
                if reports:
                    background._notify(40 + 60.0 * k / max(len(results), 1),
                                       "Busco los informes de la carta %s…" % row["clave"])
                    seen, pct = {}, 40 + 60.0 * k / max(len(results), 1)

                    def tick(seen=seen, pct=pct):
                        at = seen.pop("at", None)
                        if at:
                            background._notify(pct, "Leo el informe escaneado %s (página %d de %d)…" % at)
                    try:
                        told = _in_thread(lambda row=row, seen=seen: sgm_datos.collect(
                            row, root, cancelled=background.cancel_requested, ocr=can_ocr,
                            notify=lambda *at: seen.update(at=at)), tick=tick)
                    except sgm.Cancelled:
                        lines.append("- Detenido antes de vectorizarla.")
                        continue
                told["can_ocr"] = can_ocr
                background._notify(40 + 60.0 * k / max(len(results), 1),
                                   "Vectorizo la carta %s (contactos, estructuras y fondo)…" % row["clave"])
                before = set(QgsProject.instance().mapLayers())
                try:
                    out = imp(pdf=res["pdf"], folder=res["folder"], output_name="Contactos %s" % row["clave"],
                              labels=labels, report_rows=told["rows"], measures_from=data_from,
                              source={"cita": sgm_datos.chart_cite(row), "liga": sgm.pdf_url(row)})
                except ToolError as exc:
                    lines.append("- No pude vectorizarla: %s" % exc)
                    continue
                new = [i for i in QgsProject.instance().mapLayers() if i not in before]
                for lid in new:                      # nombres cortos con la clave
                    lyr = QgsProject.instance().mapLayer(lid)
                    nm = lyr.name()
                    if nm.startswith("Estructuras "):
                        lyr.setName("Estructuras %s" % row["clave"])
                    elif nm.startswith("Zonas de alteración "):
                        lyr.setName("Zonas de alteración %s" % row["clave"])
                    elif nm.startswith("Datos estructurales "):
                        lyr.setName(sgm.data_name(row["clave"], (out.get("measures") or {}).get("report")))
                    elif nm.startswith("Carta ") and nm.endswith("(fondo)"):
                        lyr.setName("Carta %s (fondo)" % row["clave"])
                _group(new, "SGM · %s %s" % (row["clave"], row["nombre"]))
                made += new
                outputs = [os.path.basename(p) for p in sorted(os.listdir(res["folder"]))
                           if p.lower().endswith((".gpkg", ".tif"))]
                if any(n.startswith("Datos estructurales ") for n in _names(new)) or told["reports"]:
                    biblio = sgm_datos.write_biblio(res["folder"], row, told["reports"], told["counts"],
                                                    chart=(out.get("measures") or {}).get("total", 0) >
                                                    (out.get("measures") or {}).get("report", 0))
                    outputs.append(os.path.basename(biblio))
                sgm.write_readme(root, row, res["products"], outputs)
                lines.append("- Vectorizada: %s" % _short(out.get("message", "")))
                lines.append("- Capas: %s (etiquetas de los contactos apagadas)" % ", ".join(_names(new)))
                zones = out.get("alteration") or {}
                if zones.get("total"):
                    lines.append("- Zonas de alteración: %d, sacadas del rayado de la carta (borde aproximado; %d sin rótulo, por revisar)" % (
                        zones["total"], zones["no_label"]))
                lines += _data_lines(out, told, reports, sgm_datos.report_folder(row, root), row["clave"], data_from)
            others = res["products"]
            lines.append("- Carpeta: %s (LEEME_Owen.txt con las ligas%s)" % (
                res["folder"], (" y %d productos más del SGM: geofísica, geoquímica…" % len(others))
                if others else ""))
            lines.append("- Página de la carta en el SGM: %s" % sgm.page_url(row))
            lines.append("")
        for code, msg in errors:
            lines.append("- ✗ **%s**: %s" % (code, msg))
        if unknown:
            lines.append("El SGM no tiene en PDF: %s." % ", ".join(unknown))
        if background.cancel_requested() and len(results) + len(errors) < len(rows):
            lines.append("Detenido: faltaron %d carta(s)." % (len(rows) - len(results) - len(errors)))
        refresh_index(root)
        msg = "\n".join(lines).strip()
        if not results:
            raise ToolError(msg or "No pude bajar ninguna carta del SGM.")
        return {"message": msg, "layers": made, "folder": os.path.join(root, sgm.FOLDER),
                "charts": [r["row"]["clave"] for r in results], "seconds": round(time.time() - t0, 1),
                "errors": [{"code": c, "error": e} for c, e in errors]}

    def _names(ids):
        from qgis.core import QgsProject
        found = (QgsProject.instance().mapLayer(i) for i in ids)
        return [lyr.name() for lyr in found if lyr is not None]

    def _data_lines(out, told, asked, folder, code="", data_from="informe"):
        """Renglones del resumen sobre los rumbos y echados y de dónde salen."""
        info = out.get("measures") or {}
        res = []
        if info.get("total"):
            res.append("- Datos estructurales: %d rumbos y echados (%d de los símbolos de la carta, %d del PDF de sus "
                       "informes), con su cita en cada punto y en BIBLIOGRAFIA_Owen.txt" % (
                           info["total"], info["total"] - info["report"], info["report"]))
            if asked and not info["report"]:
                res.append("- Son provisionales: el PDF de los informes no dio mediciones y usé los símbolos dibujados")
        seen = info.get("compared") or {}
        if info.get("report") and (seen.get("same") or seen.get("differ")):
            res.append("- Comparación con los símbolos de la carta: %d coinciden y %d no (con un círculo rojo; el campo "
                       "«en_carta» dice qué dibuja la carta)" % (seen["same"], seen["differ"]))
        if data_from == "informe" and info.get("report") and seen.get("extra", 0) >= 20:
            res.append("- La carta dibuja otras %d mediciones que el informe no trae. Si las quieres: «descarga la carta "
                       "geológica %s con los símbolos de la carta»" % (seen["extra"], code))
        if info.get("no_dip"):
            res.append("- En %d mediciones no pude leer el número del echado: revísalas con el fondo" % info["no_dip"])
        if told["ocr"] and info.get("report"):
            res.append("- %d de esas mediciones vienen de páginas escaneadas, leídas con OCR: compáralas con el PDF (el "
                       "campo «nota» lo dice)" % told["ocr"])
        if told["scanned"] and (told["ocr"] or not info.get("report")):
            names = ", ".join("%s (%d)" % x for x in told["scanned"])
            res.append("- Páginas escaneadas que faltan por leer: %s. Pídeme la carta otra vez y sigo con ellas" % names
                       if told["can_ocr"] else
                       "- El informe tiene páginas escaneadas que no puedo leer: %s. Dime «instala "
                       "el lector de texto» y pídeme la carta otra vez" % names)
        if asked and told["errors"]:
            res.append("- No pude leer los informes de la carta (%s). Pídemela otra vez más tarde para agregar sus "
                       "mediciones" % _short(told["errors"][0], 160))
            if told["missing"]:
                res.append("- Si esas ligas te abren en el navegador, guarda los PDF en %s y pídeme otra vez la carta: "
                           "%s" % (folder, " · ".join(told["missing"][:4])))
        elif asked and not told["reports"]:
            res.append("- El SGM no liga informes a esta carta")
        return res

    def _short(text, limit=420):
        """Primera parte del informe de import_map_pdf (sin el detalle de georreferencia)."""
        t = " ".join(str(text).split())
        if len(t) <= limit:
            return t
        cut = t[:limit].rfind(". ")
        return t[:cut + 1] if cut > 80 else t[:limit].rsplit(" ", 1)[0] + "…"

    def _group(layer_ids, name):
        from qgis.core import QgsProject
        proj = QgsProject.instance()
        root = proj.layerTreeRoot()
        old = root.findGroup(name)
        group = old if old is not None else root.insertGroup(0, name)
        order = ("Datos estructurales ", "Estructuras ", "Zonas de alteración ", "Contactos ")       # de arriba abajo; el fondo, al final

        def rank(lid):
            lyr = proj.mapLayer(lid)
            return next((i for i, p in enumerate(order) if lyr is not None and lyr.name().startswith(p)), len(order))
        for lid in sorted(layer_ids, key=rank):
            node = root.findLayer(lid)
            if node is None:
                continue
            clone = node.clone()
            group.addChildNode(clone)
            node.parent().removeChildNode(node)

    @reg.tool("show_sgm_index",
              "Muestra en el mapa el índice de cartas geológico-mineras del SGM disponibles en PDF (1:50 000 o "
              "1:250 000), con las que ya bajaste rellenas. No necesita Internet.",
              [Param("scale", "string", "50000 (por omisión) o 250000", required=False),
               Param("zoom", "boolean", "acercar el mapa al índice", required=False, default=False)],
              risk="view", aliases={"escala": "scale", "acercar": "zoom"})
    def show_sgm_index(scale=None, zoom=False):
        return show_index(_root(), _scale(scale), str(zoom).lower() in ("true", "1"))

    @reg.tool("sgm_charts_for_area",
              "Dice qué cartas geológico-mineras del SGM (1:50 000 o 1:250 000) caen en un polígono, sin bajarlas.",
              [Param("area", "string", "capa de polígonos (sus entidades seleccionadas o todas)"),
               Param("scale", "string", "50000 (por omisión) o 250000", required=False)],
              risk="read", aliases={"poligono": "area", "polygon": "area", "layer": "area", "capa": "area",
                                    "escala": "scale"})
    def sgm_charts_for_area(area, scale=None):
        lyr = qtools.resolve_layer(area, vector=True)
        rows = charts_in_area(lyr, _scale(scale))
        if not rows:
            return {"message": "Ninguna carta geológica del SGM cae en «%s»." % lyr.name(), "charts": []}
        lines = ["En «%s» caen %d carta(s) geológicas del SGM:" % (lyr.name(), len(rows)), ""]
        lines += ["- **%s** — %s" % (r["clave"], r["nombre"]) for r in rows]
        lines += ["", "Pídeme «descarga las cartas geológicas que caen en %s» para bajarlas y vectorizarlas." %
                  lyr.name()]
        return {"message": "\n".join(lines), "charts": [r["clave"] for r in rows]}

    @reg.tool("load_sgm_layers",
              "Carga al mapa capas de cartas geológicas del SGM YA descargadas y vectorizadas, sin volver a "
              "vectorizar: contactos (unidades), estructuras (fallas, pliegues), datos estructurales (rumbos y "
              "echados), alteración (zonas rayadas) y/o la carta de fondo georreferenciada. Entran sueltas arriba de la lista. Sin claves: la carta más reciente.",
              [Param("what", "string", "qué capas: contactos, estructuras, datos estructurales, alteración, fondo o todo (varias "
                     "separadas por comas)",
                     required=False, default="contactos, estructuras, datos estructurales, alteración, fondo"),
               Param("codes", "array", "claves de las cartas (p. ej. G14-C67); por omisión, la más reciente",
                     required=False),
               Param("all", "boolean", "de todas las cartas descargadas", required=False, default=False)],
              risk="edit",
              aliases={"que": "what", "capas": "what", "layers": "what", "parts": "what", "claves": "codes",
                       "cartas": "codes", "clave": "codes", "code": "codes", "todas": "all"})
    def load_sgm_layers(what="contactos, estructuras, datos estructurales, alteración, fondo", codes=None, all=False):
        from qgis.core import QgsProject, QgsRasterLayer, QgsVectorLayer
        from ..core import sgm
        root = _root()
        got = {d["clave"]: d for d in sgm.downloaded(root)}
        if not got:
            raise ToolError("No hay cartas geológicas del SGM descargadas en «%s». Pídeme, p. ej., «descarga la "
                            "carta geológica G14-C67»." % os.path.join(root, sgm.FOLDER))
        parts = sgm.parts_in(what) or list(sgm.ALL_PARTS)
        if isinstance(codes, str):
            codes = sgm.codes_in(codes) or [c.strip().upper() for c in codes.split(",") if c.strip()]
        codes = [c.upper() for c in (codes or [])]
        if str(all).lower() in ("true", "1", "si", "sí", "yes"):
            codes = sorted(got)
        if not codes:
            codes = [sgm.latest(root)["clave"]]
        missing = [c for c in codes if c not in got]
        if missing and len(missing) == len(codes):
            raise ToolError("No tengo descargada%s %s. Descargadas: %s." % (
                "s" if len(missing) > 1 else "", ", ".join(missing), ", ".join(sorted(got))))
        proj = QgsProject.instance()
        tree = proj.layerTreeRoot()
        loaded, notes, pos = [], [], 0

        def already(src, name):
            for n in tree.findLayers():
                l = n.layer()
                if l is not None and l.name() == name and os.path.normcase(l.source().split("|")[0]) == \
                        os.path.normcase(src.split("|")[0]):
                    return True
            return False

        for code in codes:
            if code not in got:
                continue
            out = sgm.outputs(got[code])
            if not out["gpkg"] and parts != ["fondo"]:
                notes.append("%s está descargada pero sin vectorizar: pídeme «vectoriza la carta geológica %s»." % (
                    code, code))
                continue
            plan = []
            for part in ("datos", "estructuras", "alteracion", "contactos", "fondo"):   # de arriba abajo: puntos … fondo
                if part not in parts:
                    continue
                if part == "fondo":
                    if not out["fondo"]:
                        notes.append("%s no tiene la carta de fondo (vuelve a vectorizarla para crearla)." % code)
                        continue
                    plan.append(("Carta %s (fondo)" % code, out["fondo"], "raster"))
                else:
                    layer_name, label = {"contactos": ("unidades", "Contactos %s"),
                                         "estructuras": ("estructuras", "Estructuras %s"),
                                         "alteracion": ("alteracion", "Zonas de alteración %s"),
                                         "datos": ("datos_estructurales",
                                                   sgm.data_name("%s", sgm.has_report_data(out["gpkg"])))}[part]
                    plan.append((label % code, "%s|layername=%s" % (out["gpkg"], layer_name), "vector"))
            for name, src, kind in plan:
                if already(src, name):
                    notes.append("«%s» ya estaba en el mapa." % name)
                    continue
                lyr = QgsRasterLayer(src, name) if kind == "raster" else QgsVectorLayer(src, name, "ogr")
                if "layername=alteracion" in src and (not lyr.isValid() or not lyr.featureCount()):
                    if parts != list(sgm.ALL_PARTS):
                        notes.append(("La carta %s no trae zonas de alteración." if lyr.isValid() else "%s se vectorizó antes de que Owen leyera las zonas de "
                                      "alteración: vuelve a descargar la carta geológica para tenerlas.") % code)
                    continue
                if not lyr.isValid():
                    if "datos_estructurales" in src:
                        if parts != list(sgm.ALL_PARTS):
                            notes.append("%s se vectorizó sin rumbos y echados: pídeme «vectoriza la carta geológica "
                                         "%s» para agregarlos." % (code, code))
                    elif "estructuras" in src:
                        notes.append("%s no tiene estructuras extraídas." % code)
                    else:
                        notes.append("No pude abrir «%s»." % name)
                    continue
                if kind == "vector":
                    from ..core import geo_style
                    if "layername=alteracion" in src:
                        geo_style.style_alteration(lyr)
                    geo_style.only_present(lyr)          # las vectorizadas antes traen guardados todos los símbolos
                if kind == "vector" and name.startswith("Contactos"):
                    lyr.setLabelsEnabled(False)          # etiquetas configuradas pero apagadas (como al vectorizar)
                    if "fondo" in parts:
                        lyr.setOpacity(0.6)               # para ver la carta a través de las unidades
                proj.addMapLayer(lyr, False)
                tree.insertLayer(pos, lyr)
                pos += 1
                lid = lyr.id()
                qtools._push_undo("capa '%s'" % name, lambda lid=lid: QgsProject.instance().removeMapLayer(lid))
                loaded.append((lid, name))
        if not loaded:
            raise ToolError(" ".join(notes) or "No cargué ninguna capa.")
        msg = "Cargué %d capa(s) del SGM: %s." % (len(loaded), ", ".join("«%s»" % n for _i, n in loaded))
        if missing:
            msg += " No tengo descargada%s %s." % ("s" if len(missing) > 1 else "", ", ".join(missing))
        if notes:
            msg += " " + " ".join(notes)
        return {"message": msg, "layers": [i for i, _n in loaded]}

    @reg.tool("list_sgm_downloads",
              "Lista las cartas geológicas del SGM que ya están en la carpeta de descargas y si ya están "
              "vectorizadas.",
              [], risk="read")
    def list_sgm_downloads():
        from ..core import settings, sgm
        root = settings.download_dir()
        got = sgm.downloaded(root) if root else []
        if not got:
            return {"message": "Todavía no hay cartas geológicas del SGM en tu carpeta de descargas.", "charts": []}
        lines = ["Cartas geológicas del SGM descargadas (%s):" % os.path.join(root, sgm.FOLDER), ""]
        for d in got:
            row = sgm.lookup(d["clave"]) or {"nombre": ""}
            lines.append("- **%s** — %s: %s" % (d["clave"], row["nombre"], "vectorizada" if d["vector"]
                                                else "sólo el PDF"))
        return {"message": "\n".join(lines), "charts": [d["clave"] for d in got]}

    return reg
