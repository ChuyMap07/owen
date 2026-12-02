"""Corrección topológica de una capa vectorial: geometrías inválidas, duplicadas, traslapes y huecos entre
polígonos vecinos, nodos que casi se tocan (ajuste) y partes diminutas. Crea una capa nueva; la original no cambia."""

from qgis.core import (QgsFeature, QgsGeometry, QgsProject, QgsSpatialIndex, QgsVectorLayer, QgsWkbTypes)

from .registry import RISK_EDIT, Param, ToolError


def _poly(layer):
    return QgsWkbTypes.geometryType(layer.wkbType()) == QgsWkbTypes.GeometryType.PolygonGeometry \
        if hasattr(QgsWkbTypes, "GeometryType") else layer.geometryType() == 2


def _line(layer):
    return QgsWkbTypes.geometryType(layer.wkbType()) == QgsWkbTypes.GeometryType.LineGeometry \
        if hasattr(QgsWkbTypes, "GeometryType") else layer.geometryType() == 1


def register(qtools):
    reg = qtools.registry

    @reg.tool("fix_topology",
              "Corrige la topología de una capa vectorial y crea una capa nueva: repara geometrías inválidas "
              "(moños, autointersecciones), quita duplicadas, ajusta vértices que casi se tocan (tolerancia), y en "
              "polígonos quita los traslapes y rellena los huecos pequeños entre vecinos. Usa check_data_quality "
              "para sólo revisar.",
              [Param("layer", "string", "capa vectorial"),
               Param("tolerance", "number", "distancia de ajuste en unidades de la capa (p. ej. 1 = 1 m en UTM); "
                                            "0 = sin ajuste", required=False),
               Param("overlaps", "boolean", "quitar traslapes entre polígonos", required=False, default=True),
               Param("gaps", "number", "rellenar huecos entre polígonos de hasta esta área (m²); 0 = no",
                     required=False),
               Param("duplicates", "boolean", "quitar geometrías duplicadas", required=False, default=True)],
              risk=RISK_EDIT, aliases={"capa": "layer", "tolerancia": "tolerance", "snap": "tolerance",
                                       "traslapes": "overlaps", "huecos": "gaps", "max_gap_area": "gaps",
                                       "duplicados": "duplicates"})
    def fix_topology(layer, tolerance=None, overlaps=True, gaps=None, duplicates=True):
        src = qtools.resolve_layer(layer, vector=True)
        if src.featureCount() > 50000:
            raise ToolError("'%s' tiene %d entidades; para tantas usa la caja de herramientas (v.clean de GRASS)."
                            % (src.name(), src.featureCount()))
        poly, line = _poly(src), _line(src)
        geographic = src.crs().isGeographic()
        tol = float(tolerance) if tolerance not in (None, "") else (0.000005 if geographic else 0.05)
        report = []
        feats = []
        fixed = 0
        for f in src.getFeatures():
            g = QgsGeometry(f.geometry())
            if g.isNull() or g.isEmpty():
                report_null = True
                continue
            if not g.isGeosValid():
                g2 = g.makeValid()
                if poly:     # makeValid puede dejar líneas sueltas: sólo las partes de polígono
                    g2 = _only_polygons(g2)
                if g2 and not g2.isEmpty():
                    g = g2
                    fixed += 1
            nf = QgsFeature(f)
            nf.setGeometry(g)
            feats.append(nf)
        dropped_null = src.featureCount() - len(feats)
        if fixed:
            report.append("reparé %d geometría(s) inválida(s)" % fixed)
        if dropped_null:
            report.append("quité %d entidad(es) sin geometría" % dropped_null)
        if duplicates:
            seen, keep, dup = [], [], 0
            index = QgsSpatialIndex()
            for nf in feats:
                g = nf.geometry()
                same = [i for i in index.intersects(g.boundingBox()) if keep[i].geometry().isGeosEqual(g)]
                if same:
                    dup += 1
                    continue
                nf.setId(len(keep))
                index.addFeature(nf)
                keep.append(nf)
            feats = keep
            if dup:
                report.append("quité %d geometría(s) duplicada(s)" % dup)
        if tol > 0 and (poly or line) and len(feats) > 1:
            moved = _snap(feats, tol)
            if moved:
                report.append("ajusté %d entidad(es) a sus vecinas (tolerancia %g)" % (moved, tol))
        if poly and overlaps:
            n_ov, area = _remove_overlaps(feats)
            if n_ov:
                report.append("quité %d traslape(s) (%s)" % (n_ov, _area(area, geographic)))
        if poly and gaps not in (None, "", 0, "0"):
            n_gap, area = _fill_gaps(feats, float(gaps))
            if n_gap:
                report.append("rellené %d hueco(s) entre vecinos (%s)" % (n_gap, _area(area, geographic)))
            else:
                report.append("no había huecos cerrados de hasta %s (un espacio abierto entre polígonos se cierra "
                              "con la tolerancia de ajuste, p. ej. «con tolerancia de 50 m»)"
                              % _area(float(gaps), geographic))
        wkb = QgsWkbTypes.displayString(QgsWkbTypes.multiType(src.wkbType()))
        out = QgsVectorLayer("%s?crs=%s" % (wkb, src.crs().authid()), "%s (topología corregida)" % src.name(),
                             "memory")
        out.dataProvider().addAttributes(src.fields().toList())
        out.updateFields()
        for nf in feats:
            g = nf.geometry()
            g.convertToMultiType()
            nf.setGeometry(g)
        out.dataProvider().addFeatures(feats)
        out.updateExtents()
        out.setRenderer(src.renderer().clone()) if src.renderer() else None
        QgsProject.instance().addMapLayer(out)
        qtools.mark_result(out)
        lid = out.id()
        qtools._push_undo("capa '%s'" % out.name(), lambda: QgsProject.instance().removeMapLayer(lid))
        still = sum(1 for nf in feats if not nf.geometry().isGeosValid())
        msg = ("Corregí la topología de '%s': %s." % (
            src.name(), "; ".join(report) if report else "no encontré nada que corregir") +
            " Resultado: '%s' (%d entidades; la capa original no cambió)." % (out.name(), len(feats)))
        if still:
            msg += " Ojo: %d geometría(s) siguen inválidas." % still
        if poly and gaps in (None, "", 0, "0"):
            msg += " Si quieres rellenar huecos entre polígonos, dime hasta qué área (p. ej. «huecos de hasta 5000 m²»)."
        return {"message": msg, "layer_id": lid}

    def _only_polygons(g):
        if QgsWkbTypes.geometryType(g.wkbType()) == QgsWkbTypes.geometryType(QgsWkbTypes.Polygon):
            return g
        parts = [p for p in g.asGeometryCollection()
                 if QgsWkbTypes.geometryType(p.wkbType()) == QgsWkbTypes.geometryType(QgsWkbTypes.Polygon)]
        return QgsGeometry.unaryUnion(parts) if parts else None

    def _area(a, geographic):
        return ("%.6f grados²" % a) if geographic else ("%.1f m²" % a if a < 10000 else "%.2f ha" % (a / 10000.0))

    def _snap(feats, tol):
        """Ajusta los vértices de cada entidad a los de las anteriores (cierra huecos y quita astillas finas)."""
        from qgis.analysis import QgsGeometrySnapper
        ref = QgsVectorLayer("%s?crs=EPSG:4326" % QgsWkbTypes.displayString(feats[0].geometry().wkbType()),
                             "ref", "memory")
        ref.dataProvider().addFeatures(feats)
        snapper = QgsGeometrySnapper(ref)
        moved = 0
        for nf in feats:
            g = nf.geometry()
            s = snapper.snapGeometry(g, tol)
            if s and not s.isEmpty() and not s.isGeosEqual(g) and s.isGeosValid():
                nf.setGeometry(s)
                moved += 1
        return moved

    def _remove_overlaps(feats):
        """El área traslapada se queda con la primera entidad (por orden de la tabla)."""
        index = QgsSpatialIndex()
        count, area = 0, 0.0
        for i, nf in enumerate(feats):
            nf.setId(i)
        for nf in feats:
            g = nf.geometry()
            for j in index.intersects(g.boundingBox()):
                other = feats[j].geometry()
                if g.intersects(other):
                    inter = g.intersection(other)
                    a = inter.area() if inter and not inter.isEmpty() else 0
                    if a > 0:
                        g = g.difference(other)
                        count += 1
                        area += a
            g = _only_polygons(g) or g
            nf.setGeometry(g)
            index.addFeature(nf)
        return count, area

    def _fill_gaps(feats, max_area):
        """Huecos interiores de la unión de todos los polígonos, de hasta max_area: se pegan al vecino con el
        que comparten más borde."""
        union = QgsGeometry.unaryUnion([nf.geometry() for nf in feats])
        holes = []
        for part in (union.asMultiPolygon() if union.isMultipart() else [union.asPolygon()]):
            for ring in part[1:]:
                h = QgsGeometry.fromPolygonXY([ring])
                if 0 < h.area() <= max_area:
                    holes.append(h)
        count, area = 0, 0.0
        for h in holes:
            best, best_len = None, 0.0
            border = h.convertToType(QgsWkbTypes.geometryType(QgsWkbTypes.LineString))
            for nf in feats:
                if not nf.geometry().boundingBox().intersects(h.boundingBox()):
                    continue
                shared = nf.geometry().buffer(1e-6 if nf.geometry().boundingBox().width() < 10 else 0.01, 2) \
                    .intersection(border)
                ln = shared.length() if shared else 0
                if ln > best_len:
                    best, best_len = nf, ln
            if best is not None:
                g = best.geometry().combine(h)
                best.setGeometry(_only_polygons(g) or g)
                count += 1
                area += h.area()
        return count, area
