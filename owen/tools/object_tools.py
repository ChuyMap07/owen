"""Objetos reconocidos con IA (v18): guardarlos como polígonos, medir los aciertos y revisarlos uno por uno desde el chat."""

import os
import re

from qgis.core import (QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsEditorWidgetSetup, QgsFeature,
                       QgsField, QgsFields, QgsFillSymbol, QgsGeometry, QgsMarkerSymbol, QgsProject, QgsRendererCategory, QgsSpatialIndex,
                       QgsVectorFileWriter, QgsVectorLayer)

from ..core import objects as O
from ..core.text import normalize
from .registry import RISK_EDIT, RISK_VIEW, Param, ToolError

try:                                        # QGIS 3.28 sólo acepta QVariant en QgsField
    from qgis.PyQt.QtCore import QVariant
    _STR, _DBL = QVariant.String, QVariant.Double
except (ImportError, AttributeError):
    from qgis.PyQt.QtCore import QMetaType
    _STR, _DBL = QMetaType.Type.QString, QMetaType.Type.Double

ZONE = "owen_zona_ia"            # zona que miró el modelo (WKT en el SRC de la capa)
_COLORS = {O.PENDING: "#ffcc00", O.GOOD: "#16a34a", O.BAD: "#dc2626", O.DOUBT: "#7c3aed"}
_RESULT = {"Acierto": "#16a34a", "Falso": "#dc2626", "Omitido": "#2563eb"}


def out_path(name):
    from ..core import settings
    root = settings.download_dir()
    root = os.path.join(root, "Objetos") if root else QgsProject.instance().homePath() or settings.data_dir()
    os.makedirs(root, exist_ok=True)
    base = re.sub(r"[^\w\-]+", "_", normalize(name)).strip("_")[:80] or "objetos"
    path, i = os.path.join(root, base + ".gpkg"), 2
    while os.path.exists(path):
        path, i = os.path.join(root, "%s_%d.gpkg" % (base, i)), i + 1
    return path


def _style(layer, field, colors):
    point = layer.geometryType() == 0
    cats = []
    for value, color in colors.items():
        if point:
            symbol = QgsMarkerSymbol.createSimple({"color": color, "size": "2.6", "outline_color": "white"})
        else:
            soft = "%d,%d,%d,40" % tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
            symbol = QgsFillSymbol.createSimple({"color": soft, "outline_color": color, "outline_width": "0.5"})
        cats.append(QgsRendererCategory(value, symbol, value))
    layer.setRenderer(QgsCategorizedSymbolRenderer(field, cats))


def store(qtools, name, crs, fields, rows, geometry="MultiPolygon"):
    """Guarda filas [(QgsGeometry, [valores])] en un GeoPackage y lo agrega al proyecto (se puede deshacer)."""
    from qgis.core import QgsCoordinateTransformContext
    mem = QgsVectorLayer(geometry, name, "memory")
    mem.setCrs(crs)
    provider = mem.dataProvider()
    spec = QgsFields()
    for fname, kind in fields:
        spec.append(QgsField(fname, kind))
    provider.addAttributes(spec)
    mem.updateFields()
    features = []
    for geom, values in rows:
        f = QgsFeature(mem.fields())
        geom.convertToMultiType()
        f.setGeometry(geom)
        f.setAttributes(values)
        features.append(f)
    provider.addFeatures(features)
    path = out_path(name)
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName, options.layerName = "GPKG", "objetos"
    done = QgsVectorFileWriter.writeAsVectorFormatV3(mem, path, QgsCoordinateTransformContext(), options)
    if getattr(done[0], "value", done[0]) != 0:
        raise ToolError("No pude guardar %s: %s" % (path, done[1]))
    layer = QgsVectorLayer("%s|layername=objetos" % path, name, "ogr")
    if not layer.isValid():
        raise ToolError("No pude abrir %s." % path)
    QgsProject.instance().addMapLayer(layer)
    qtools.mark_result(layer)
    lid = layer.id()
    qtools._push_undo("capa '%s'" % name, lambda: QgsProject.instance().removeMapLayer(lid))
    return layer


def _shape(wkb, step, square):
    """Contorno de píxeles → contorno limpio: sin escalones y, en edificios, con esquinas rectas."""
    raw = QgsGeometry()
    raw.fromWkb(wkb)
    geom = raw.simplify(step)
    if square and not geom.isEmpty():
        right = geom.orthogonalize(1e-8, 1000, 20)
        if right is not None and not right.isEmpty() and right.isGeosValid() and abs(right.area() - raw.area()) < 0.25 * raw.area():
            geom = right
    if geom.isEmpty() or not geom.isGeosValid():
        geom = raw.makeValid()
    return geom


def add_objects(qtools, name, crs_wkt, rows, zone=None, area_layer=None):
    """Capa de objetos lista para revisar. `rows`: [(QgsGeometry o wkb, clase, confianza)]; con `area_layer` se quedan los de adentro."""
    crs = QgsCoordinateReferenceSystem.fromWkt(crs_wkt)
    limit = None
    if area_layer is not None:
        move = QgsCoordinateTransform(area_layer.crs(), crs, QgsProject.instance())
        shapes = []
        for f in (area_layer.getSelectedFeatures() if area_layer.selectedFeatureCount() else area_layer.getFeatures()):
            g = QgsGeometry(f.geometry())
            g.transform(move)
            shapes.append(g)
        limit = QgsGeometry.unaryUnion(shapes)
    from qgis.core import QgsDistanceArea
    measure = QgsDistanceArea()
    measure.setSourceCrs(crs, QgsProject.instance().transformContext())
    measure.setEllipsoid(crs.ellipsoidAcronym() or "WGS84")
    out = []
    for geom, kind, conf in rows:
        if limit is not None and not limit.contains(geom.pointOnSurface()):
            continue
        out.append((geom, [None, kind, conf, round(measure.measureArea(geom), 1), O.PENDING]))
    out.sort(key=lambda r: -(r[1][2] or 0))
    layer = store(qtools, name, crs, [("clase", _STR), ("confianza", _DBL), ("area_m2", _DBL), (O.FIELD, _STR)],
                  [(g, v[1:]) for g, v in out])
    prepare(layer)
    seen = limit if limit is not None else zone
    if seen is not None:
        layer.setCustomProperty(ZONE, seen.asWkt(3))
    return layer


def prepare(layer):
    """Lista desplegable y colores por revisión."""
    layer.setEditorWidgetSetup(layer.fields().indexOf(O.FIELD), QgsEditorWidgetSetup("ValueMap", {"map": [{s: s} for s in O.STATES]}))
    _style(layer, O.FIELD, _COLORS)


def objects_layer(qtools, ref=None):
    """La capa de objetos que se nombra o la más reciente."""
    from .qgis_tools import own_layers
    if ref and normalize(ref) not in qtools.ACTIVE_REFS:
        layer = qtools.resolve_layer(ref, vector=True)
        if layer.geometryType() != 2:
            raise ToolError("'%s' no es una capa de polígonos con objetos." % layer.name())
        return layer
    ready = [x for x in own_layers(qtools.project) if isinstance(x, QgsVectorLayer) and x.fields().indexOf(O.FIELD) >= 0
             and x.fields().indexOf("confianza") >= 0]
    if not ready:
        raise ToolError("No hay una capa de objetos reconocidos. Primero pide, por ejemplo, «detecta los edificios en la ortofoto».")
    order = list(qtools.result_order)
    return max(ready, key=lambda x: order.index(x.id()) if x.id() in order else -1)


def register(qtools):
    reg = qtools.registry

    def _metric(layer):
        """SRC en metros para medir encimados."""
        if not layer.crs().isGeographic():
            return layer.crs()
        from .geo_tools import utm_for
        return QgsCoordinateReferenceSystem(utm_for(layer))

    def _shapes(layer, crs, conf=False):
        move = QgsCoordinateTransform(layer.crs(), crs, QgsProject.instance())
        out = {}
        at = layer.fields().indexOf("confianza") if conf else -1
        for f in layer.getFeatures():
            g = QgsGeometry(f.geometry())
            if g.isEmpty():
                continue
            g.transform(move)
            if layer.geometryType() == 2 and not g.isGeosValid():
                g = g.makeValid()
            out[f.id()] = (g, float(f[at]) if at >= 0 and isinstance(f[at], (int, float)) else None)
        return out

    @reg.tool("evaluate_objects",
              "Compara los objetos que reconoció la IA con una capa de referencia (edificios, árboles… dibujados o verificados): aciertos, falsos, "
              "omitidos, precisión, exhaustividad y F1, y qué confianza mínima conviene. Crea una capa con cada caso.",
              [Param("detected", "string", "capa de objetos reconocidos (vacío = la más reciente)", required=False),
               Param("reference", "string", "capa de referencia: polígonos o puntos"),
               Param("overlap", "number", "encimado mínimo para contar como acierto (0.5 = 50 %)", required=False, default=0.5),
               Param("area", "string", "capa con la zona donde la referencia está completa", required=False)],
              risk=RISK_EDIT, aliases={"layer": "detected", "detections": "detected", "referencia": "reference", "truth": "reference", "iou": "overlap",
                                       "zona": "area"})
    def evaluate_objects(reference, detected=None, overlap=0.5, area=None):
        det = objects_layer(qtools, detected)
        ref = qtools.resolve_layer(reference, vector=True)
        if ref.id() == det.id():
            raise ToolError("La referencia debe ser otra capa: los objetos reales, no los que marcó la IA.")
        if ref.geometryType() not in (0, 2):
            raise ToolError("La referencia debe ser de polígonos o de puntos.")
        overlap = float(overlap)
        if not 0.1 <= overlap <= 0.95:
            raise ToolError("El encimado mínimo va de 0.1 a 0.95 (0.5 es lo habitual).")
        crs = _metric(det)
        D, R = _shapes(det, crs, True), _shapes(ref, crs)
        zone, note = None, ""
        if area:
            zone = QgsGeometry.unaryUnion([g for g, _c in _shapes(qtools.resolve_layer(area, vector=True), crs).values()])
        elif det.customProperty(ZONE):
            zone = QgsGeometry.fromWkt(det.customProperty(ZONE))
            zone.transform(QgsCoordinateTransform(det.crs(), crs, QgsProject.instance()))
        if zone is None or zone.isEmpty():
            zone = QgsGeometry.fromRect(QgsGeometry.unaryUnion([g for g, _c in D.values()]).boundingBox()) if D else None
            note = " No sé qué zona miró el modelo; comparé sólo el rectángulo de los objetos encontrados. Para no perder omitidos, indica la zona."
        if zone is not None:
            engine = QgsGeometry.createGeometryEngine(zone.constGet())
            engine.prepareGeometry()

            def inside(g):
                point = g if g.type() == 0 else g.pointOnSurface()
                return engine.contains(point.constGet())
            D = {k: v for k, v in D.items() if inside(v[0])}
            R = {k: v for k, v in R.items() if inside(v[0])}
        if not R:
            raise ToolError("'%s' no tiene objetos en la zona que miró el modelo. Sin ellos no se pueden contar aciertos." % ref.name())
        index = QgsSpatialIndex()
        for k, (g, _c) in R.items():
            f = QgsFeature(k)
            f.setGeometry(g)
            index.addFeature(f)
        points, pairs, shared = ref.geometryType() == 0, [], 0.0
        for k, (g, _c) in D.items():
            for r in index.intersects(g.boundingBox()):
                other = R[r][0]
                if points:
                    if g.contains(other):
                        pairs.append((k, r, 1.0))
                    continue
                common = g.intersection(other).area()
                if common > 0:
                    shared += common
                    pairs.append((k, r, common / (g.area() + other.area() - common)))
        confidences = {k: c for k, (_g, c) in D.items()}
        found = O.match(pairs, confidences, overlap)
        taken = set(found.values())
        precision, recall, f1 = O.scores(len(found), len(D) - len(found), len(R) - len(taken))
        best = {(d, r): i for d, r, i in pairs}
        rows = []
        for k, (g, c) in D.items():
            rows.append((g, ["Acierto" if k in found else "Falso", c, round(best[(k, found[k])], 2) if k in found and not points else None]))
        for k, (g, _c) in R.items():
            if k not in taken:
                rows.append((g.buffer(1.5, 6) if points else g, ["Omitido", None, None]))
        back = QgsCoordinateTransform(crs, det.crs(), QgsProject.instance())
        for g, _v in rows:
            g.transform(back)
        name = "Aciertos de %s" % det.name()
        layer = store(qtools, name, det.crs(), [("resultado", _STR), ("confianza", _DBL), ("encimado", _DBL)], rows)
        _style(layer, "resultado", _RESULT)
        lines = ["Comparé %d objetos reconocidos con %d de '%s'." % (len(D), len(R), ref.name()),
                 "- Aciertos: %d. Falsos: %d. Omitidos: %d." % (len(found), len(D) - len(found), len(R) - len(taken)),
                 "- Precisión: %s. De lo que marcó, eso es verdad." % O.percent(precision),
                 "- Exhaustividad: %s. De lo que hay, eso encontró." % O.percent(recall),
                 "- F1: %s." % O.percent(f1)]
        if not points:
            total = sum(g.area() for g, _c in D.values()) + sum(g.area() for g, _c in R.values()) - shared
            lines.append("- Coincidencia de superficie: %s." % O.percent(min(1.0, shared / total) if total else None))
        tip = O.advice(O.sweep(pairs, confidences, len(R), overlap), f1)
        if tip:
            lines.append("- Con confianza mínima de %.2f mejora: precisión %s, exhaustividad %s, F1 %s." % (
                tip[0], O.percent(tip[1]), O.percent(tip[2]), O.percent(tip[3])))
        if len(R) < 30:
            lines.append("Son pocos objetos de referencia: toma estos porcentajes como una idea, no como un resultado firme.")
        lines.append("En '%s' los aciertos van en verde, los falsos en rojo y los omitidos en azul. Los porcentajes valen para esta imagen y esta zona.%s" % (
            name, note))
        return {"message": "\n".join(lines), "layers": [layer.name()], "precision": precision, "recall": recall, "f1": f1,
                "found": len(found), "false": len(D) - len(found), "missed": len(R) - len(taken)}

    def _count(layer):
        out = dict.fromkeys(O.STATES, 0)
        for f in layer.getFeatures():
            value = f[O.FIELD]
            out[value if value in out else O.PENDING] += 1
        return out

    @reg.tool("review_objects",
              "Revisa uno por uno los objetos que reconoció la IA: acerca el mapa al siguiente y guarda tu respuesta. mark = correcto, incorrecto, "
              "dudoso o siguiente, para el objeto que se está viendo.",
              [Param("layer", "string", "capa de objetos (vacío = la más reciente)", required=False),
               Param("mark", "string", "respuesta para el objeto que se ve", required=False)],
              risk=RISK_VIEW, aliases={"capa": "layer", "estado": "mark", "respuesta": "mark"})
    def review_objects(layer=None, mark=None):
        current = qtools.project.mapLayer(O.REVIEW["layer"]) if O.REVIEW["layer"] else None
        lyr = current if current is not None and (mark or not layer) else objects_layer(qtools, layer)
        at = lyr.fields().indexOf(O.FIELD)
        if at < 0:
            raise ToolError("'%s' no tiene el campo «revision». Se crea al reconocer objetos con Owen." % lyr.name())
        said = ""
        if mark:
            state = O.verdict(mark)
            if state is None:
                raise ToolError("Contesta «correcto», «incorrecto», «dudoso» o «siguiente».")
            fid = O.REVIEW["fid"]
            if current is None or fid is None:
                raise ToolError("No hay un objeto en revisión. Escribe «revisa los objetos» para empezar.")
            if state != "saltar":
                old = lyr.getFeature(fid)[O.FIELD]
                if not lyr.dataProvider().changeAttributeValues({fid: {at: state}}):
                    raise ToolError("No pude guardar la respuesta en '%s'." % lyr.name())
                lid = lyr.id()

                def undo():
                    target = QgsProject.instance().mapLayer(lid)
                    if target is not None:
                        target.dataProvider().changeAttributeValues({fid: {at: old}})
                        target.triggerRepaint()
                qtools._push_undo("revisión de un objeto", undo)
                said = "Guardado: %s. " % state.lower()
        states = {f.id(): f[O.FIELD] for f in lyr.getFeatures()}
        turn = O.order(states)
        if O.REVIEW["layer"] == lyr.id() and O.REVIEW["fid"] in states:            # después del que se acaba de ver
            k = turn.index(O.REVIEW["fid"]) + 1
            turn = turn[k:] + turn[:k]
        left = [k for k in turn if states[k] not in (O.GOOD, O.BAD, O.DOUBT)]
        done = len(states) - len(left)
        if not left:
            O.REVIEW.update(layer=None, fid=None)
            lyr.removeSelection()
            lyr.triggerRepaint()
            return {"message": "%sYa revisaste los %d objetos de '%s'. Escribe «termina la revisión» para quitar los incorrectos." % (
                said, len(states), lyr.name())}
        O.REVIEW.update(layer=lyr.id(), fid=left[0])
        f = lyr.getFeature(left[0])
        lyr.selectByIds([left[0]])
        lyr.triggerRepaint()
        canvas = qtools.active_canvas()
        box = QgsCoordinateTransform(lyr.crs(), canvas.mapSettings().destinationCrs(), QgsProject.instance()).transformBoundingBox(
            f.geometry().boundingBox())
        box.grow(max(box.width(), box.height()) * 1.2)
        canvas.setExtent(box)
        canvas.refresh()
        conf = f["confianza"]
        return {"message": "%sObjeto %d de %d en '%s': %s%s. ¿Está bien? Contesta «correcto», «incorrecto», «dudoso» o «siguiente»." % (
            said, done + 1, len(states), lyr.name(), f["clase"], ", confianza %.2f" % conf if isinstance(conf, (int, float)) else "")}

    @reg.tool("finish_object_review",
              "Termina la revisión de objetos: crea una capa sin los incorrectos y calcula la precisión con lo que revisaste, con su margen de error.",
              [Param("layer", "string", "capa de objetos (vacío = la que se está revisando)", required=False)],
              risk=RISK_EDIT, aliases={"capa": "layer"})
    def finish_object_review(layer=None):
        current = qtools.project.mapLayer(O.REVIEW["layer"]) if O.REVIEW["layer"] else None
        lyr = current if current is not None and not layer else objects_layer(qtools, layer)
        if lyr.fields().indexOf(O.FIELD) < 0:
            raise ToolError("'%s' no tiene el campo «revision». Se crea al reconocer objetos con Owen." % lyr.name())
        n = _count(lyr)
        checked = n[O.GOOD] + n[O.BAD]
        if not checked and not n[O.DOUBT]:
            raise ToolError("Todavía no has revisado ningún objeto de '%s'. Escribe «revisa los objetos»." % lyr.name())
        names = [f.name() for f in lyr.fields() if f.name() != "fid"]
        rows = [(QgsGeometry(f.geometry()), [f[x] for x in names]) for f in lyr.getFeatures() if f[O.FIELD] != O.BAD]
        name = "%s (revisado)" % lyr.name()
        out = store(qtools, name, lyr.crs(), [(x, lyr.fields().field(x).type()) for x in names], rows)
        prepare(out)
        if lyr.customProperty(ZONE):
            out.setCustomProperty(ZONE, lyr.customProperty(ZONE))
        O.REVIEW.update(layer=None, fid=None)
        lyr.removeSelection()
        lines = ["Creé '%s' con %d objetos. Quité %d incorrectos; '%s' sigue completa." % (name, len(rows), n[O.BAD], lyr.name()),
                 "- Correctos: %d. Incorrectos: %d. Dudosos: %d. Por revisar: %d." % (n[O.GOOD], n[O.BAD], n[O.DOUBT], n[O.PENDING])]
        if checked:
            p = n[O.GOOD] / checked
            if n[O.PENDING] or n[O.DOUBT]:
                low, high = O.wilson(n[O.GOOD], checked)
                lines.append("- Precisión estimada: %s, entre %s y %s con una confianza del 95 %%, según los %d que revisaste." % (
                    O.percent(p), O.percent(low), O.percent(high), checked))
            else:
                lines.append("- Precisión: %s. Revisaste todos." % O.percent(p))
        lines.append("Esta revisión no cuenta lo que la IA no vio. Para eso hace falta una capa de referencia y «compara los objetos con la capa…».")
        return {"message": "\n".join(lines), "layers": [out.name()], "precision": n[O.GOOD] / checked if checked else None}
