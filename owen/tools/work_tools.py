"""Herramientas de trabajo para las clases: carpeta de salida, conversión de geometrías, Voronoi, áreas y sus
estadísticas, valores vacíos, duplicados, estadísticas por polígono, mapas de densidad, bivariados y
multivariados, atlas, procesos en lote (cargar carpeta, buffers, reproyectar, exportar, revisar geometrías),
scripts de PyQGIS listos para usar y PostGIS (importar capas y ejecutar SQL)."""

import os
import re

from qgis.core import (QgsDistanceArea, QgsFeature, QgsField, QgsProject, QgsRasterLayer, QgsVectorLayer,
                       QgsWkbTypes)

from ..core.text import normalize
from . import rkit
from .registry import RISK_EDIT, RISK_READ, Param, ToolError

BIV_COLORS = {  # Joshua Stevens, 3 × 3 (fila = variable 1, columna = variable 2)
    (1, 1): "#e8e8e8", (1, 2): "#ace4e4", (1, 3): "#5ac8c8",
    (2, 1): "#dfb0d6", (2, 2): "#a5add3", (2, 3): "#5698b9",
    (3, 1): "#be64ac", (3, 2): "#8c62aa", (3, 3): "#3b4994"}
LEVELS = {1: "bajo", 2: "medio", 3: "alto"}


def _ftype(kind):
    try:
        from qgis.PyQt.QtCore import QVariant
        return {"int": QVariant.Int, "double": QVariant.Double, "str": QVariant.String}[kind]
    except (ImportError, AttributeError):
        from qgis.PyQt.QtCore import QMetaType
        return {"int": QMetaType.Type.Int, "double": QMetaType.Type.Double, "str": QMetaType.Type.QString}[kind]


def _cap(s):
    return s[:1].upper() + s[1:]


def register(qtools):
    reg = qtools.registry

    def project():
        return QgsProject.instance()

    def _add(lyr, mark=True, group=None):
        if group:
            project().addMapLayer(lyr, False)
            root = project().layerTreeRoot()
            g = root.findGroup(group)
            if g is None:
                g = root.insertGroup(0, group)
            g.addLayer(lyr)
        else:
            project().addMapLayer(lyr)
        if mark:
            qtools.mark_result(lyr)
        lid = lyr.id()
        qtools._push_undo("capa '%s'" % lyr.name(), lambda: QgsProject.instance().removeMapLayer(lid))
        return lyr

    def _vector(ref, geom=None):
        lyr = qtools.resolve_layer(ref)
        if not isinstance(lyr, QgsVectorLayer):
            raise ToolError("'%s' no es una capa vectorial." % lyr.name())
        if geom is not None and lyr.geometryType() != geom:
            kinds = {QgsWkbTypes.PointGeometry: "puntos", QgsWkbTypes.LineGeometry: "líneas",
                     QgsWkbTypes.PolygonGeometry: "polígonos"}
            raise ToolError("'%s' no es de %s." % (lyr.name(), kinds.get(geom, "ese tipo")))
        return lyr

    from . import travel_tools
    travel_tools.register(qtools, _add)

    def _field(lyr, name, numeric=False):
        if not name:
            return None
        names = lyr.fields().names()
        if name in names:
            return name
        n = normalize(str(name))
        for f in names:
            if normalize(f) == n:
                return f
        try:
            return qtools._field(lyr, name)
        except Exception:  # noqa: BLE001
            pass
        hits = [f for f in names if n in normalize(f) or normalize(f) in n]
        if len(hits) == 1:
            return hits[0]
        raise ToolError("'%s' no tiene el campo '%s'. Campos: %s." % (lyr.name(), name, ", ".join(names)))

    def _da(lyr):
        da = QgsDistanceArea()
        da.setSourceCrs(lyr.crs(), project().transformContext())
        da.setEllipsoid(project().ellipsoid() if project().ellipsoid() not in ("", "NONE") else "EPSG:7019")
        return da

    def _can_add_fields(lyr):
        pr = lyr.dataProvider()
        caps = pr.capabilities()
        try:
            from qgis.core import QgsVectorDataProvider
            return bool(caps & QgsVectorDataProvider.AddAttributes) and \
                bool(caps & QgsVectorDataProvider.ChangeAttributeValues)
        except (AttributeError, TypeError):
            from qgis.core import Qgis
            return bool(caps & Qgis.VectorProviderCapability.AddAttributes) and \
                bool(caps & Qgis.VectorProviderCapability.ChangeAttributeValues)

    def _write_field(lyr, name, kind, values):
        """Escribe (o reescribe) un campo en la capa; si el formato no lo permite, crea una copia en memoria."""
        if lyr.isEditable():
            raise ToolError("'%s' está en edición: guarda o descarta los cambios y vuelve a pedírmelo." % lyr.name())
        target = lyr
        if not _can_add_fields(lyr):
            target = lyr.materialize(_all_request())
            target.setName("%s (con %s)" % (lyr.name(), name))
            values = {nf.id(): values.get(of.id()) for of, nf in zip(lyr.getFeatures(), target.getFeatures())}
            _add(target)
        pr = target.dataProvider()
        idx = target.fields().indexOf(name)
        created = idx < 0
        if created:
            pr.addAttributes([QgsField(name, _ftype(kind))])
            target.updateFields()
            idx = target.fields().indexOf(name)
        pr.changeAttributeValues({fid: {idx: v} for fid, v in values.items()})
        target.updateFields()
        target.triggerRepaint()
        if created and target is lyr:
            lid = lyr.id()

            def undo():
                L = QgsProject.instance().mapLayer(lid)
                if L is not None:
                    i = L.fields().indexOf(name)
                    if i >= 0:
                        L.dataProvider().deleteAttributes([i])
                        L.updateFields()
            qtools._push_undo("campo '%s' de '%s'" % (name, lyr.name()), undo)
        return target

    def _all_request():
        from qgis.core import QgsFeatureRequest
        return QgsFeatureRequest()

    def _label_field(lyr):
        names = lyr.fields().names()
        for p in ("nomgeo", "nom_mun", "nombre", "nom", "name", "municipio", "localidad", "nom_loc"):
            for f in names:
                if normalize(f).startswith(p):
                    return f
        return None

    def _stats(vals):
        import statistics as st
        vals = sorted(v for v in vals if v is not None)
        if not vals:
            return None
        return {"n": len(vals), "suma": sum(vals), "min": vals[0], "max": vals[-1], "media": st.mean(vals),
                "mediana": st.median(vals), "desv": st.pstdev(vals) if len(vals) > 1 else 0.0}

    # ------------------------------------------------------------------ carpeta de salida
    @reg.tool("make_output_folder",
              "Crea una carpeta de resultados (con subcarpetas opcionales, p. ej. 'vectores, rasters, mapas') junto "
              "al proyecto o en Documentos y hace que los resultados de Owen se guarden ahí.",
              [Param("name", "string", "nombre de la carpeta", required=False, default="resultados"),
               Param("subfolders", "string", "subcarpetas separadas por comas", required=False),
               Param("parent", "string", "carpeta donde crearla (vacío = la del proyecto o Documentos)",
                     required=False)],
              risk=RISK_EDIT, aliases={"nombre": "name", "folder": "name", "carpeta": "name",
                                       "subcarpetas": "subfolders", "path": "parent", "ruta": "parent"})
    def make_output_folder(name="resultados", subfolders=None, parent=None):
        base = parent or project().homePath()
        if not base or not os.path.isdir(base):
            home = os.path.expanduser("~")
            base = next((p for p in (os.path.join(home, "Documents"), os.path.join(home, "Documentos"), home)
                         if os.path.isdir(p)), home)
        name = (name or "resultados").strip().strip('"').strip("'")
        path = name if os.path.isabs(name) else os.path.join(base, re.sub(r'[<>:"|?*]+', "_", name))
        os.makedirs(path, exist_ok=True)
        subs = [s.strip() for s in re.split(r"[,;]| y ", str(subfolders or "")) if s.strip()]
        for s in subs:
            os.makedirs(os.path.join(path, re.sub(r'[<>:"/\\|?*]+', "_", s)), exist_ok=True)
        project().writeEntry("owen", "output_folder", path)
        msg = "Carpeta de resultados lista: %s. Desde ahora guardo ahí los rásters y capas que genere (y es la " \
              "carpeta por defecto para exportar)." % path
        if subs:
            msg += " Subcarpetas creadas: %s." % ", ".join(subs)
        return {"message": msg, "path": path}


    def _hulls(lyr, fld):
        from qgis.core import QgsGeometry
        groups = {}
        for f in lyr.getFeatures():
            if f.hasGeometry():
                groups.setdefault(f[fld] if fld else "todos", []).append(f.geometry())
        out = QgsVectorLayer("Polygon?crs=%s" % lyr.crs().authid(), "%s a poligonos" % lyr.name(), "memory")
        pr = out.dataProvider()
        pr.addAttributes([QgsField(fld or "grupo", _ftype("str")), QgsField("n_puntos", _ftype("int"))])
        out.updateFields()
        feats, few = [], []
        for k, gs in groups.items():
            hull = QgsGeometry.collectGeometry(gs).convexHull()
            if hull.isNull() or hull.type() != QgsWkbTypes.PolygonGeometry:
                few.append(str(k))
                continue
            nf = QgsFeature(out.fields())
            nf.setGeometry(hull)
            nf.setAttributes([str(k), len(gs)])
            feats.append(nf)
        pr.addFeatures(feats)
        out.updateExtents()
        _add(out)
        msg = ("Convertí '%s' a polígonos (envolvente convexa por %s): %d polígonos en '%s'." % (
            lyr.name(), fld, len(feats), out.name())) if fld else \
            ("Convertí '%s' a polígonos (envolvente convexa de todos los puntos): %d polígonos en '%s'." % (
                lyr.name(), len(feats), out.name()))
        if few:
            msg += " Hay %d grupo(s) con menos de 3 puntos que no forman polígono: %s." % (len(few), ", ".join(few[:8]))
        if not fld:
            msg += (" Otras formas de pasar puntos a polígonos: un polígono por grupo (field), buffer (method "
                    "'buffer'), áreas de influencia de Voronoi/Thiessen ('voronoi') o envolvente cóncava ('concava').")
        return {"message": msg, "layers": [out.name()]}

    # ------------------------------------------------------------------ conversión de geometrías
    @reg.tool("convert_geometry",
              "Convierte el tipo de geometría de una capa: líneas o polígonos → puntos (vértices, puntos cada cierta "
              "distancia, centroides o extremos), polígonos ↔ líneas, y puntos → polígonos (envolvente convexa por "
              "grupo, envolvente cóncava, buffer o Voronoi). Crea una capa nueva.",
              [Param("layer", "string", "capa de entrada"),
               Param("to", "string", "puntos | lineas | poligonos", enum=["puntos", "lineas", "poligonos"]),
               Param("method", "string", "vertices | intervalo | centroides | extremos (a puntos); envolvente | "
                     "concava | buffer | voronoi (puntos a polígonos)", required=False),
               Param("distance", "number", "distancia del intervalo o del buffer (unidades de la capa)",
                     required=False),
               Param("field", "string", "campo para agrupar (un polígono por valor)", required=False)],
              risk=RISK_EDIT, aliases={"input": "layer", "a": "to", "target": "to", "tipo": "to", "metodo": "method",
                                       "distancia": "distance", "campo": "field", "group": "field"})
    def convert_geometry(layer, to, method=None, distance=None, field=None):
        lyr = _vector(layer)
        to = normalize(str(to or ""))
        to = "puntos" if to.startswith(("punt", "point")) else "lineas" if to.startswith(("lin", "line")) else \
            "poligonos" if to.startswith(("pol", "area")) else to
        m = normalize(str(method or ""))
        gt = lyr.geometryType()
        fld = _field(lyr, field) if field else None
        P, L, A = QgsWkbTypes.PointGeometry, QgsWkbTypes.LineGeometry, QgsWkbTypes.PolygonGeometry
        note = ""
        if to == "puntos" and gt in (L, A):
            if m.startswith(("interv", "cada", "distan")) or distance:
                d = float(distance or 100)
                alg, prm, how = "native:pointsalonglines", {"DISTANCE": d}, "un punto cada %g" % d
                if gt == A:
                    note = " Los puntos van sobre el contorno de los polígonos."
            elif m.startswith(("centro", "centroid")):
                alg, prm, how = "native:centroids", {"ALL_PARTS": False}, "centroides"
            elif m.startswith(("extrem", "inicio", "nodos")):
                alg, prm, how = "native:extractspecificvertices", {"VERTICES": "0,-1"}, "extremos (inicio y fin)"
            else:
                alg, prm, how = "native:extractvertices", {}, "vértices"
        elif to == "lineas" and gt == A:
            alg, prm, how = "native:polygonstolines", {}, "contornos"
        elif to == "poligonos" and gt == L:
            alg, prm, how = "native:linestopolygons", {}, "líneas cerradas a polígonos"
        elif to == "poligonos" and gt == P:
            if m.startswith("bu"):
                d = float(distance or 500)
                alg, prm, how = "native:buffer", {"DISTANCE": d, "SEGMENTS": 16, "DISSOLVE": False}, \
                    "buffer de %g" % d
            elif m.startswith(("vor", "thies")):
                return voronoi_polygons(layer)
            elif m.startswith(("conc", "concav")):
                alg, prm, how = "native:concavehull", {"ALPHA": 0.3, "HOLES": False}, "envolvente cóncava"
                if fld:
                    note = " La envolvente cóncava no agrupa: es una para toda la capa."
            else:
                return _hulls(lyr, fld)
        else:
            raise ToolError("No sé convertir '%s' (%s) a %s." % (lyr.name(), QgsWkbTypes.geometryDisplayString(gt),
                                                                to or "?"))
        prm.update({"INPUT": lyr, "OUTPUT": "memory:"})
        out = rkit.run(alg, prm)["OUTPUT"]
        if isinstance(out, str):
            out = QgsVectorLayer(out, "x", "ogr")
        out.setName("%s a %s" % (lyr.name(), to))
        _add(out)
        tip = ""
        if gt == P and to == "poligonos" and not m:
            tip = (" Otras formas de pasar puntos a polígonos: buffer (method 'buffer'), áreas de influencia de "
                   "Voronoi/Thiessen ('voronoi') o envolvente cóncava ('concava').")
        return {"message": "Convertí '%s' a %s (método: %s): %d entidades en '%s'.%s%s" % (
            lyr.name(), to, how, out.featureCount(), out.name(), note, tip), "layers": [out.name()]}

    @reg.tool("voronoi_polygons",
              "Polígonos de Voronoi (Thiessen): el área de influencia de cada punto. Opcionalmente los recorta con "
              "un polígono (municipio, cuenca…).",
              [Param("layer", "string", "capa de puntos"),
               Param("clip", "string", "polígono para recortar", required=False),
               Param("buffer", "number", "margen alrededor de los puntos (%)", required=False, default=10)],
              risk=RISK_EDIT, aliases={"points": "layer", "puntos": "layer", "recortar": "clip", "mask": "clip"})
    def voronoi_polygons(layer, clip=None, buffer=10):
        lyr = _vector(layer, QgsWkbTypes.PointGeometry)
        out = rkit.run("native:voronoipolygons", {"INPUT": lyr, "BUFFER": float(buffer or 0), "OUTPUT": "memory:"})
        out = out["OUTPUT"]
        if clip:
            cl = _vector(clip, QgsWkbTypes.PolygonGeometry)
            out = rkit.run("native:clip", {"INPUT": out, "OVERLAY": cl, "OUTPUT": "memory:"})["OUTPUT"]
        out.setName("Voronoi %s" % lyr.name())
        from qgis.core import QgsFillSymbol, QgsSingleSymbolRenderer
        out.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
            {"color": "255,255,255,0", "outline_color": "#6a51a3", "outline_width": "0.4"})))
        _add(out)
        return {"message": "Polígonos de Voronoi (Thiessen) de '%s': %d áreas de influencia%s en '%s'; cada una "
                           "conserva los atributos de su punto." % (
                               lyr.name(), out.featureCount(), (" recortadas con '%s'" % clip) if clip else "",
                               out.name()), "layers": [out.name()]}

    # ------------------------------------------------------------------ áreas
    @reg.tool("polygon_areas",
              "Calcula el área de los polígonos (elipsoidal, correcta aunque la capa esté en grados) en un campo "
              "nuevo (area_ha, area_km2 o area_m2) y da sus estadísticas: total, mínimo, máximo, media, mediana, "
              "desviación estándar y el polígono mayor y menor. layer 'todas' = todas las capas de polígonos.",
              [Param("layer", "string", "capa de polígonos o 'todas'"),
               Param("units", "string", "ha | km2 | m2", required=False, default="ha", enum=["ha", "km2", "m2"]),
               Param("perimeter", "boolean", "agregar también el perímetro en km", required=False, default=False)],
              risk=RISK_EDIT, aliases={"input": "layer", "capa": "layer", "unidades": "units", "unit": "units",
                                       "perimetro": "perimeter"})
    def polygon_areas(layer, units="ha", perimeter=False):
        u = normalize(str(units or "ha")).replace("²", "2").replace(" ", "")
        u = "km2" if u.startswith("km") else "m2" if u.startswith("m") else "ha"
        div = {"ha": 1e4, "km2": 1e6, "m2": 1.0}[u]
        if normalize(str(layer)) in ("todas", "todas las capas", "all", "todos", "todos los poligonos"):
            lyrs = [l for l in project().mapLayers().values() if isinstance(l, QgsVectorLayer)
                    and l.geometryType() == QgsWkbTypes.PolygonGeometry and not l.customProperty("owen/hidden")]
            if not lyrs:
                raise ToolError("No hay capas de polígonos.")
        else:
            lyrs = [_vector(layer, QgsWkbTypes.PolygonGeometry)]
        msgs = []
        for lyr in lyrs:
            da = _da(lyr)
            vals, per, names = {}, {}, {}
            lf = _label_field(lyr)
            for f in lyr.getFeatures():
                g = f.geometry()
                if g is None or g.isEmpty():
                    continue
                vals[f.id()] = round(da.measureArea(g) / div, 4)
                if perimeter:
                    per[f.id()] = round(da.measurePerimeter(g) / 1000.0, 4)
                names[f.id()] = str(f[lf]) if lf else "id %d" % f.id()
            if not vals:
                msgs.append("'%s' no tiene polígonos." % lyr.name())
                continue
            target = _write_field(lyr, "area_" + u, "double", vals)
            if perimeter:
                _write_field(target, "perim_km", "double", per)
            s = _stats(list(vals.values()))
            big = max(vals, key=vals.get)
            small = min(vals, key=vals.get)
            uu = {"ha": "ha", "km2": "km²", "m2": "m²"}[u]
            msgs.append("En '%s' (campo area_%s): %d polígonos, total %s %s; mínimo %s (%s), máximo %s (%s), media "
                        "%s, mediana %s, desviación estándar %s %s." % (
                            target.name(), u, s["n"], "{:,.2f}".format(s["suma"]),
                            uu, "{:,.2f}".format(s["min"]), names[small], "{:,.2f}".format(s["max"]), names[big],
                            "{:,.2f}".format(s["media"]), "{:,.2f}".format(s["mediana"]), "{:,.2f}".format(s["desv"]),
                            uu))
            if perimeter:
                msgs.append("También agregué el perímetro en el campo perim_km.")
        return {"message": "Calculé áreas elipsoidales (%s). %s" % (project().ellipsoid() or "GRS80", " ".join(msgs))}

    # ------------------------------------------------------------------ calidad de los datos
    @reg.tool("find_empty_values",
              "Busca campos vacíos (NULL, texto vacío o solo espacios) en una capa: cuántos hay por campo y "
              "selecciona los registros que tienen alguno.",
              [Param("layer", "string", "capa"),
               Param("fields", "array", "campos a revisar (vacío = todos)", required=False)],
              risk=RISK_READ, aliases={"input": "layer", "campos": "fields", "field": "fields"})
    def find_empty_values(layer, fields=None):
        lyr = _vector(layer)
        if isinstance(fields, str):
            fields = [f for f in re.split(r"[,;]", fields) if f.strip()]
        flds = [_field(lyr, f.strip()) for f in fields] if fields else lyr.fields().names()
        counts = {f: 0 for f in flds}
        sel = []
        total = 0
        for feat in lyr.getFeatures():
            total += 1
            empty = False
            for f in flds:
                v = feat[f]
                if v is None or (hasattr(v, "isNull") and v.isNull()) or (isinstance(v, str) and not v.strip()) \
                        or str(v) == "NULL":
                    counts[f] += 1
                    empty = True
            if empty:
                sel.append(feat.id())
        lyr.selectByIds(sel)
        bad = [(f, n) for f, n in counts.items() if n]
        if not bad:
            return {"message": "'%s' no tiene campos vacíos en %d registros (%d campos revisados)." % (
                lyr.name(), total, len(flds))}
        return {"message": "'%s': %d de %d registros tienen algún campo vacío (los dejé seleccionados). Por campo: "
                           "%s. Puedes revisarlos en la tabla de atributos («Mostrar seleccionados»)." % (
                               lyr.name(), len(sel), total,
                               "; ".join("%s %d (%.0f%%)" % (f, n, 100.0 * n / total) for f, n in
                                         sorted(bad, key=lambda x: -x[1])))}

    @reg.tool("remove_duplicates",
              "Elimina registros duplicados: por los campos indicados (p. ej. la clave), por todos los atributos, o "
              "por geometría repetida. Crea una capa nueva sin duplicados y dice cuántos quitó.",
              [Param("layer", "string", "capa"),
               Param("fields", "array", "campos que definen un duplicado (vacío = todos)", required=False),
               Param("by_geometry", "boolean", "duplicados por geometría idéntica", required=False, default=False)],
              risk=RISK_EDIT, aliases={"input": "layer", "campos": "fields", "field": "fields", "key": "fields",
                                       "geometria": "by_geometry"})
    def remove_duplicates(layer, fields=None, by_geometry=False):
        lyr = _vector(layer)
        if isinstance(fields, str):
            fields = [f for f in re.split(r"[,;]", fields) if f.strip()]
        if by_geometry:
            out = rkit.run("native:deleteduplicategeometries", {"INPUT": lyr, "OUTPUT": "memory:"})["OUTPUT"]
            how = "geometría idéntica"
        else:
            flds = [_field(lyr, f.strip()) for f in fields] if fields else lyr.fields().names()
            out = rkit.run("native:removeduplicatesbyattribute", {"INPUT": lyr, "FIELDS": flds,
                                                                  "OUTPUT": "memory:"})["OUTPUT"]
            how = "los campos %s" % ", ".join(flds) if fields else "todos los atributos"
        removed = lyr.featureCount() - out.featureCount()
        out.setName("%s sin duplicados" % lyr.name())
        _add(out)
        return {"message": "Quité %d duplicado(s) de '%s' (por %s): quedan %d registros en '%s'. La capa original "
                           "no se modificó." % (removed, lyr.name(), how, out.featureCount(), out.name()),
                "layers": [out.name()]}

    # ------------------------------------------------------------------ estadísticas por polígono
    @reg.tool("stats_by_polygon",
              "Estadísticas de una capa (p. ej. localidades) dentro de cada polígono (p. ej. municipio): cuántas "
              "entidades hay y la suma, media, mínimo y máximo de los campos numéricos indicados (p. ej. POB). "
              "Crea una capa nueva de polígonos con esos campos.",
              [Param("layer", "string", "capa a resumir (puntos, líneas o polígonos)"),
               Param("polygons", "string", "polígonos donde se resume"),
               Param("fields", "array", "campos numéricos a resumir (vacío = solo el conteo)", required=False),
               Param("stats", "string", "suma, media, min, max, mediana (separadas por comas)", required=False,
                     default="suma,media")],
              risk=RISK_EDIT, aliases={"points": "layer", "join": "layer", "zones": "polygons", "zonas": "polygons",
                                       "por": "polygons", "campos": "fields", "field": "fields",
                                       "estadisticas": "stats"})
    def stats_by_polygon(layer, polygons, fields=None, stats="suma,media"):
        lyr = _vector(layer)
        pol = _vector(polygons, QgsWkbTypes.PolygonGeometry)
        if isinstance(fields, str):
            fields = [f for f in re.split(r"[,;]", fields) if f.strip()]
        flds = [_field(lyr, f.strip()) for f in (fields or [])]
        codes = {"cuenta": 0, "conteo": 0, "count": 0, "suma": 5, "sum": 5, "media": 6, "promedio": 6, "mean": 6,
                 "min": 3, "minimo": 3, "max": 4, "maximo": 4, "mediana": 7, "median": 7, "desv": 8, "std": 8}
        want = [codes[s] for s in re.findall(r"[a-z]+", normalize(str(stats or "suma,media"))) if s in codes]
        want = sorted(set([0] + want))
        prm = {"INPUT": pol, "JOIN": lyr, "PREDICATE": [0], "JOIN_FIELDS": flds, "SUMMARIES": want,
               "DISCARD_NONMATCHING": False, "OUTPUT": "memory:"}
        if not flds:
            out = rkit.run("native:countpointsinpolygon", {"POLYGONS": pol, "POINTS": lyr, "FIELD": "conteo",
                                                           "OUTPUT": "memory:"})["OUTPUT"] \
                if lyr.geometryType() == QgsWkbTypes.PointGeometry else \
                rkit.run("native:joinbylocationsummary", dict(prm, JOIN_FIELDS=[lyr.fields().names()[0]],
                                                              SUMMARIES=[0]))["OUTPUT"]
        else:
            out = rkit.run("native:joinbylocationsummary", prm)["OUTPUT"]
        out.setName("%s por %s" % (lyr.name(), pol.name()))
        _add(out)
        new = [f for f in out.fields().names() if f not in pol.fields().names()]
        lf = _label_field(out)
        top = ""
        key = next((f for f in new if f.endswith("_sum")), None) or next((f for f in new if "count" in f or
                                                                        f == "conteo"), None)
        if key:
            rows = sorted(((f[key] or 0, str(f[lf]) if lf else str(f.id())) for f in out.getFeatures()),
                          key=lambda x: -float(x[0] or 0))[:5]
            top = " Mayores por %s: %s." % (key, "; ".join("%s %s" % (n, "{:,.0f}".format(float(v))) for v, n in rows))
        return {"message": "Resumí '%s' por cada polígono de '%s' en '%s' (campos nuevos: %s).%s" % (
            lyr.name(), pol.name(), out.name(), ", ".join(new), top) if top else
            "Resumí '%s' por cada polígono de '%s' en '%s' (campos nuevos: %s)." % (
                lyr.name(), pol.name(), out.name(), ", ".join(new)), "layers": [out.name()]}

    # ------------------------------------------------------------------ cartografía temática
    def _values(lyr, expr_or_field):
        from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils
        fld = None
        try:
            fld = _field(lyr, expr_or_field)
        except ToolError:
            pass
        out = {}
        if fld:
            for f in lyr.getFeatures():
                v = f[fld]
                try:
                    out[f.id()] = float(v)
                except (TypeError, ValueError):
                    pass
            return out, fld
        ex = QgsExpression(expr_or_field)
        if ex.hasParserError():
            raise ToolError("'%s' no es un campo de '%s' ni una expresión válida." % (expr_or_field, lyr.name()))
        ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(lyr))
        for f in lyr.getFeatures():
            ctx.setFeature(f)
            v = ex.evaluate(ctx)
            try:
                out[f.id()] = float(v)
            except (TypeError, ValueError):
                pass
        return out, expr_or_field

    def _density(lyr, field):
        fld = _field(lyr, field)
        da = _da(lyr)
        vals = {}
        for f in lyr.getFeatures():
            a = da.measureArea(f.geometry()) / 1e6 if f.geometry() else 0
            try:
                vals[f.id()] = round(float(f[fld]) / a, 3) if a else None
            except (TypeError, ValueError):
                vals[f.id()] = None
        return fld, vals

    @reg.tool("density_map",
              "Mapa de densidad (p. ej. densidad de población = habitantes / km²) de una capa de polígonos: calcula "
              "el área elipsoidal, crea el campo 'densidad' y aplica simbología graduada (Jenks, 5 clases).",
              [Param("layer", "string", "capa de polígonos"),
               Param("field", "string", "campo con la cantidad (p. ej. POB)"),
               Param("classes", "integer", "número de clases", required=False, default=5),
               Param("method", "string", "jenks | cuantiles | intervalos iguales", required=False, default="jenks")],
              risk=RISK_EDIT, aliases={"campo": "field", "variable": "field", "clases": "classes", "metodo": "method"})
    def density_map(layer, field, classes=5, method="jenks"):
        lyr = _vector(layer, QgsWkbTypes.PolygonGeometry)
        fld, vals = _density(lyr, field)
        target = _write_field(lyr, "densidad", "double", vals)
        reg.execute("set_graduated_style", {"layer": target.id(), "field": "densidad", "classes": int(classes or 5),
                                            "method": method or "jenks", "ramp": "YlOrRd"})
        v = [x for x in vals.values() if x is not None]
        s = _stats(v)
        return {"message": "Densidad de '%s' = %s / área en km² en el campo 'densidad' de '%s', con %d clases (%s). "
                           "Va de %s a %s por km² (media %s, mediana %s)." % (
                               lyr.name(), fld, target.name(), int(classes or 5), method,
                               "{:,.1f}".format(s["min"]), "{:,.1f}".format(s["max"]), "{:,.1f}".format(s["media"]),
                               "{:,.1f}".format(s["mediana"])), "layers": [target.name()]}

    def _terciles(vals):
        v = sorted(vals.values())
        t1, t2 = v[len(v) // 3], v[(2 * len(v)) // 3]
        return t1, t2, {fid: (1 if x <= t1 else 2 if x <= t2 else 3) for fid, x in vals.items()}

    @reg.tool("bivariate_map",
              "Mapa bivariado (coroplético 3 × 3) que cruza dos variables de una capa de polígonos, p. ej. población "
              "y densidad: divide cada una en terciles (bajo, medio, alto) y combina los colores (paleta de Stevens). "
              "field2 'densidad' calcula la densidad de field1 por km². Crea el campo 'bivariado'.",
              [Param("layer", "string", "capa de polígonos"),
               Param("field1", "string", "primera variable (campo o expresión)"),
               Param("field2", "string", "segunda variable (campo, expresión o 'densidad')"),
               Param("palette", "string", "stevens | pastel (amarillo y azul que dan verde)", required=False,
                     default="stevens")],
              risk=RISK_EDIT, aliases={"var1": "field1", "variable1": "field1", "x": "field1", "var2": "field2",
                                       "variable2": "field2", "y": "field2", "fields": "field1"})
    def bivariate_map(layer, field1, field2, palette="stevens"):
        from qgis.core import QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsRendererCategory
        lyr = _vector(layer, QgsWkbTypes.PolygonGeometry)
        if isinstance(field1, list):
            field1, field2 = field1[0], (field1[1] if len(field1) > 1 else field2)
        v1, n1 = _values(lyr, field1)
        if normalize(str(field2)).startswith("dens") and "densidad" not in [normalize(f) for f in lyr.fields().names()]:
            _f, dv = _density(lyr, field1)
            v2, n2 = {k: x for k, x in dv.items() if x is not None}, "densidad (%s/km²)" % n1
        else:
            v2, n2 = _values(lyr, field2)
        common = set(v1) & set(v2)
        if len(common) < 6:
            raise ToolError("Hacen falta al menos 6 polígonos con las dos variables (hay %d)." % len(common))
        a1, b1, c1 = _terciles({k: v1[k] for k in common})
        a2, b2, c2 = _terciles({k: v2[k] for k in common})
        codes = {k: "%d-%d" % (c1[k], c2[k]) for k in common}
        target = _write_field(lyr, "bivariado", "str", codes)
        soft = normalize(str(palette or "")).startswith(("pastel", "suave"))
        if soft:
            from ..core.pastel import BIVARIATE as shades
        else:
            shades = BIV_COLORS
        cats = []
        counts = {}
        for c in codes.values():
            counts[c] = counts.get(c, 0) + 1
        for i in (3, 2, 1):
            for j in (1, 2, 3):
                key = "%d-%d" % (i, j)
                cats.append(QgsRendererCategory(key, QgsFillSymbol.createSimple(
                    {"color": shades[(i, j)], "outline_color": "#ffffff", "outline_width": "0.2"}),
                    "%s %s · %s %s (%d)" % (n1, LEVELS[i], n2, LEVELS[j], counts.get(key, 0))))
        target.setRenderer(QgsCategorizedSymbolRenderer("bivariado", cats))
        target.triggerRepaint()
        if soft:
            return {"message": "Mapa bivariado de '%s' en tonos pastel: %s contra %s. Crema = las dos bajas, amarillo = "
                               "alta sólo la primera, azul = alta sólo la segunda, verde fuerte = altas las dos. La clase "
                               "quedó en el campo 'bivariado' de '%s'." % (lyr.name(), n1, n2, target.name()),
                    "layers": [target.name()]}
        return {"message": "Mapa bivariado de '%s': %s (terciles: ≤ %s, ≤ %s, mayor) contra %s (≤ %s, ≤ %s, mayor). "
                           "La esquina gris (1-1) es bajo-bajo, el morado oscuro (3-3) alto-alto, el rosa (3-1) "
                           "alto solo en %s y el turquesa (1-3) alto solo en %s. Clase de cada polígono en el campo "
                           "'bivariado' de '%s'. Para la leyenda en el layout conviene una matriz 3 × 3 con las dos "
                           "flechas de variable." % (
                               lyr.name(), n1, "{:,.4g}".format(a1), "{:,.4g}".format(b1), n2, "{:,.4g}".format(a2),
                               "{:,.4g}".format(b2), n1, n2, target.name()), "layers": [target.name()]}

    @reg.tool("multivariate_map",
              "Mapa multivariado de una capa de polígonos con varias variables: 'indice' combina las variables "
              "estandarizadas (puntaje z promedio; las de invert restan) en un índice graduado; 'graficos' dibuja "
              "un gráfico de pastel por polígono con las variables.",
              [Param("layer", "string", "capa de polígonos"),
               Param("fields", "array", "variables (campos numéricos)"),
               Param("method", "string", "indice | graficos", required=False, default="indice"),
               Param("invert", "array", "variables donde un valor alto es 'peor' (restan en el índice)",
                     required=False)],
              risk=RISK_EDIT, aliases={"campos": "fields", "variables": "fields", "metodo": "method",
                                       "invertir": "invert"})
    def multivariate_map(layer, fields, method="indice", invert=None):
        import statistics as st
        lyr = _vector(layer, QgsWkbTypes.PolygonGeometry)
        if isinstance(fields, str):
            fields = [f for f in re.split(r"[,;]| y ", fields) if f.strip()]
        if not fields:
            fields = [f.name() for f in lyr.fields() if f.isNumeric() and not normalize(f.name()).startswith(
                ("cve", "id", "fid", "clave", "obj", "area", "shape"))][:5]
        flds = [_field(lyr, f.strip()) for f in fields]
        if len(flds) < 2:
            raise ToolError("Para un mapa multivariado hacen falta al menos 2 variables numéricas.")
        if normalize(str(method or "")).startswith(("graf", "pastel", "pie", "diagram")):
            from qgis.core import (QgsDiagramLayerSettings, QgsDiagramSettings, QgsLinearlyInterpolatedDiagramRenderer,
                                   QgsPieDiagram)
            from qgis.PyQt.QtGui import QColor
            ds = QgsDiagramSettings()
            ds.categoryAttributes = ['"%s"' % f for f in flds]
            ds.categoryLabels = flds
            ds.categoryColors = [QColor(c) for c in ("#1b9e77", "#d95f02", "#7570b3", "#e7298a", "#66a61e",
                                                     "#e6ab02")[:len(flds)]]
            ds.enabled = True
            ren = QgsLinearlyInterpolatedDiagramRenderer()
            ren.setDiagram(QgsPieDiagram())
            ren.setDiagramSettings(ds)
            ren.setClassificationField("(%s)" % " + ".join('"%s"' % f for f in flds))
            tot = [sum(float(f[x] or 0) for x in flds) for f in lyr.getFeatures()]
            ren.setLowerValue(0)
            ren.setUpperValue(max(tot) if tot else 1)
            ren.setLowerSize(__import__("qgis.PyQt.QtCore", fromlist=["QSizeF"]).QSizeF(2, 2))
            ren.setUpperSize(__import__("qgis.PyQt.QtCore", fromlist=["QSizeF"]).QSizeF(12, 12))
            lyr.setDiagramRenderer(ren)
            dls = QgsDiagramLayerSettings()
            try:
                dls.setPlacement(QgsDiagramLayerSettings.OverPoint)
            except AttributeError:
                pass
            lyr.setDiagramLayerSettings(dls)
            lyr.triggerRepaint()
            return {"message": "Dibujé un gráfico de pastel en cada polígono de '%s' con %s; el tamaño es "
                               "proporcional a la suma." % (lyr.name(), ", ".join(flds))}
        inv = [_field(lyr, f) for f in (invert or [])] if invert else []
        cols = {}
        for f in flds:
            v, _n = _values(lyr, f)
            vals = list(v.values())
            m, s = st.mean(vals), (st.pstdev(vals) or 1.0)
            cols[f] = {k: (x - m) / s * (-1 if f in inv else 1) for k, x in v.items()}
        ids = set.intersection(*[set(c) for c in cols.values()])
        idx = {k: round(sum(cols[f][k] for f in flds) / len(flds), 4) for k in ids}
        target = _write_field(lyr, "indice_mv", "double", idx)
        reg.execute("set_graduated_style", {"layer": target.id(), "field": "indice_mv", "classes": 5,
                                            "method": "cuantiles", "ramp": "RdYlBu"})
        return {"message": "Índice multivariado de '%s' con %s: promedio de los puntajes z (cada variable "
                           "estandarizada: (valor − media)/desviación), en el campo 'indice_mv', graduado en 5 "
                           "cuantiles. Valores > 0 = por encima del promedio del conjunto." % (
                               lyr.name(), ", ".join(flds) + ((" (invertidas: %s)" % ", ".join(inv)) if inv else "")),
                "layers": [target.name()]}

    # ------------------------------------------------------------------ atlas
    @reg.tool("create_atlas",
              "Atlas cartográfico: un mapa por cada entidad de una capa (p. ej. cada municipio) con título del "
              "nombre, leyenda, escala y norte. Usa el layout indicado o crea uno tamaño carta. Con export=true "
              "exporta un PDF por entidad (o uno solo con todas las páginas si single_pdf=true) a 300 dpi.",
              [Param("layer", "string", "capa de cobertura (una página por entidad)"),
               Param("field", "string", "campo con el nombre de cada página", required=False),
               Param("layout", "string", "layout a usar (vacío = crear uno)", required=False),
               Param("export", "boolean", "exportar los PDF", required=False, default=False),
               Param("single_pdf", "boolean", "un solo PDF con todas las páginas", required=False, default=False),
               Param("folder", "string", "carpeta de salida de los PDF", required=False),
               Param("filter", "string", "expresión para limitar las páginas", required=False)],
              risk=RISK_EDIT, aliases={"coverage": "layer", "cobertura": "layer", "campo": "field", "name": "field",
                                       "exportar": "export", "carpeta": "folder", "path": "folder",
                                       "expression": "filter"})
    def create_atlas(layer, field=None, layout=None, export=False, single_pdf=False, folder=None, filter=None):
        from qgis.core import QgsLayoutExporter, QgsLayoutItemLabel, QgsLayoutItemMap
        cov = _vector(layer)
        fld = _field(cov, field) if field else _label_field(cov)
        mgr = project().layoutManager()
        if layout:
            lay = mgr.layoutByName(layout)
            if lay is None:
                raise ToolError("No existe el layout '%s'." % layout)
        else:
            name = "Atlas %s" % cov.name()
            r = reg.execute("create_layout", {"name": name, "size": "carta", "orientation": "horizontal"})
            lay = mgr.layoutByName(re.search(r"'([^']+)'", r["message"]).group(1)) if "'" in r["message"] else \
                mgr.layoutByName(name)
            title = ('[%% "%s" %%]' % fld) if fld else "[% @atlas_featureid %]"
            for tool, args in (("add_layout_label", {"text": title, "font_size": 20, "bold": True,
                                                     "item_id": "titulo"}),
                               ("add_layout_legend", {"title": "Simbología"}),
                               ("add_layout_scalebar", {}), ("add_layout_north_arrow", {})):
                try:
                    reg.execute(tool, dict(args, layout=lay.name()))
                except ToolError:
                    pass
        maps = [i for i in lay.items() if isinstance(i, QgsLayoutItemMap)]
        if not maps:
            raise ToolError("El layout '%s' no tiene mapa." % lay.name())
        atlas = lay.atlas()
        atlas.setCoverageLayer(cov)
        atlas.setEnabled(True)
        atlas.setHideCoverage(False)
        if fld:
            atlas.setPageNameExpression('"%s"' % fld)
            atlas.setSortFeatures(True)
            atlas.setSortExpression('"%s"' % fld)
            atlas.setFilenameExpression("'%s_' || \"%s\"" % (re.sub(r"\W+", "_", normalize(cov.name())), fld))
        if filter:
            atlas.setFilterFeatures(True)
            atlas.setFilterExpression(filter)
        m = maps[0]
        m.setAtlasDriven(True)
        try:
            m.setAtlasScalingMode(QgsLayoutItemMap.Auto)
        except AttributeError:
            m.setAtlasScalingMode(QgsLayoutItemMap.AtlasScalingMode.Auto)
        m.setAtlasMargin(0.10)
        for it in lay.items():
            if isinstance(it, QgsLayoutItemLabel) and fld and it.text().strip() in ("", "Título", "Titulo"):
                it.setText('[%% "%s" %%]' % fld)
        n = atlas.updateFeatures()
        msg = "Atlas en el layout '%s': una página por cada entidad de '%s' (%d páginas); el mapa sigue a cada " \
              "entidad con 10%% de margen." % (lay.name(), cov.name(), n)
        if fld:
            msg += " El título de cada página es el campo %s." % fld
        if export:
            out = folder or project().readEntry("owen", "output_folder", "")[0] or project().homePath() or \
                os.path.join(os.path.expanduser("~"), "Documents")
            os.makedirs(out, exist_ok=True)
            st = QgsLayoutExporter.PdfExportSettings()
            st.dpi = 300
            if single_pdf:
                path = os.path.join(out, re.sub(r"[^\w\-]+", "_", "Atlas %s" % cov.name()) + ".pdf")
                res = QgsLayoutExporter.exportToPdf(atlas, path, st)
                ok = res[0] if isinstance(res, tuple) else res
                where = path
            else:
                res = QgsLayoutExporter.exportToPdfs(atlas, os.path.join(out, "atlas"), st)
                ok = res[0] if isinstance(res, tuple) else res
                where = out
            if ok != QgsLayoutExporter.Success:
                raise ToolError("La exportación del atlas falló (código %s)." % ok)
            msg += (" Exporté un PDF con %d páginas a 300 dpi en %s." % (n, where)) if single_pdf else \
                (" Exporté %d archivos PDF a 300 dpi en %s." % (n, where))
        else:
            msg += " Para ver cada página: Atlas › Vista previa en el diseñador; para los PDF pídeme exportarlo."
        return {"message": msg, "layout": lay.name()}

    # ------------------------------------------------------------------ procesos en lote
    VEC_EXT = (".shp", ".gpkg", ".geojson", ".json", ".kml", ".kmz", ".gml", ".tab", ".fgb")
    RAS_EXT = (".tif", ".tiff", ".img", ".jp2", ".asc", ".vrt", ".ecw", ".sid", ".nc", ".hgt", ".dem")

    @reg.tool("load_folder",
              "Carga todas las capas de una carpeta (shp, gpkg con todas sus capas, geojson, kml, tif, img, asc…) en "
              "un grupo con el nombre de la carpeta. recursive incluye subcarpetas.",
              [Param("folder", "string", "carpeta"),
               Param("recursive", "boolean", "incluir subcarpetas", required=False, default=True),
               Param("types", "string", "todas | vectoriales | raster", required=False, default="todas")],
              risk=RISK_EDIT, aliases={"path": "folder", "carpeta": "folder", "ruta": "folder", "tipos": "types"})
    def load_folder(folder, recursive=True, types="todas"):
        path = str(folder or "").strip().strip('"').strip("'")
        if not os.path.isdir(path):
            raise ToolError("No encuentro la carpeta '%s'." % folder)
        t = normalize(str(types or "todas"))
        exts = VEC_EXT + RAS_EXT if t.startswith(("tod", "all")) else VEC_EXT if t.startswith("vec") else RAS_EXT
        files, special = [], []         # special: planos CAD y geodatabases, cada uno con su lector
        for root, dirs, fns in os.walk(path):
            special += [os.path.join(root, x) for x in sorted(dirs) if x.lower().endswith(".gdb")] + \
                [os.path.join(root, x) for x in sorted(fns) if x.lower().endswith((".dxf", ".dwg", ".dgn", ".gdb.zip"))]
            dirs[:] = [d for d in dirs if not d.startswith(".") and not d.lower().endswith(".gdb")] if recursive else []
            for fn in sorted(fns):
                if fn.lower().endswith(exts) and not fn.lower().endswith("_owen.vrt"):
                    files.append(os.path.join(root, fn))
        if exts == RAS_EXT:
            special = []
        if not files and not special:
            raise ToolError("En '%s' no hay archivos espaciales." % path)
        group = os.path.basename(os.path.normpath(path)) or path
        added, bad = [], []
        for fp in files[:300]:
            base = os.path.splitext(os.path.basename(fp))[0]
            if fp.lower().endswith(RAS_EXT):
                lyrs = [QgsRasterLayer(fp, base)]
            elif fp.lower().endswith(".gpkg"):
                from osgeo import ogr
                ds = ogr.Open(fp)
                names = [ds.GetLayer(i).GetName() for i in range(ds.GetLayerCount())] if ds else []
                lyrs = [QgsVectorLayer("%s|layername=%s" % (fp, n), n, "ogr") for n in names]
                if not names:
                    lyrs = [QgsRasterLayer(fp, base)]
            else:
                lyrs = [QgsVectorLayer(fp, base, "ogr")]
            for lyr in lyrs:
                if lyr.isValid():
                    _add(lyr, mark=False, group=group)
                    added.append(lyr.name())
                else:
                    bad.append(os.path.basename(fp))
        for fp in special[:40]:
            tool = "open_arcgis" if ".gdb" in os.path.basename(fp).lower() else "open_cad"
            try:
                added += qtools.registry.execute(tool, {"path": fp})["layers"]
            except ToolError:
                bad.append(os.path.basename(fp))
        msg = "Cargué %d capa(s) de '%s' en el grupo '%s': %s." % (
            len(added), path, group, ", ".join(added[:25]) + ("…" if len(added) > 25 else ""))
        if bad:
            msg += " No pude abrir: %s." % ", ".join(bad[:10])
        return {"message": msg, "layers": added}

    def _targets(layers, geom=None, raster_ok=False):
        if not layers or (isinstance(layers, str) and normalize(layers) in ("todas", "todas las capas", "all",
                                                                           "todos")):
            out = [l for l in project().mapLayers().values()
                   if (isinstance(l, QgsVectorLayer) and l.isSpatial()) or (raster_ok and isinstance(l, QgsRasterLayer))]
            out = [l for l in out if not l.customProperty("owen/hidden") and l.providerType() not in ("wms", "xyz")
                   and "type=xyz" not in l.source()]
        else:
            if isinstance(layers, str):
                layers = [layers]
            layers = [x for item in layers for x in re.split(r",|;| y | and ", str(item)) if x.strip()]
            out = [qtools.resolve_layer(x.strip()) for x in layers]
        if geom is not None:
            out = [l for l in out if isinstance(l, QgsVectorLayer) and l.geometryType() == geom]
        if not out:
            raise ToolError("No hay capas para procesar.")
        return out

    @reg.tool("batch_process",
              "Aplica una operación a VARIAS capas de una vez (por defecto todas las vectoriales del proyecto): "
              "buffer (distance), reproject (crs, p. ej. EPSG:32614; también rásters), export (a un GeoPackage o a una "
              "carpeta en shp/geojson/gpkg), areas (campo de área en ha), fix (reparar geometrías) o check (revisar "
              "geometrías inválidas). Los resultados nuevos quedan en un grupo.",
              [Param("operation", "string", "buffer | reproject | export | areas | fix | check",
                     enum=["buffer", "reproject", "export", "areas", "fix", "check"]),
               Param("layers", "array", "capas (vacío o 'todas' = todas)", required=False),
               Param("distance", "number", "distancia del buffer (unidades de la capa; si está en grados se "
                     "reproyecta a UTM)", required=False),
               Param("crs", "string", "SRC destino de reproject", required=False),
               Param("path", "string", "GeoPackage o carpeta de salida de export", required=False),
               Param("format", "string", "gpkg | shp | geojson para export", required=False, default="gpkg")],
              risk=RISK_EDIT, aliases={"operacion": "operation", "op": "operation", "capas": "layers",
                                       "layer": "layers", "distancia": "distance", "src": "crs", "epsg": "crs",
                                       "salida": "path", "folder": "path", "formato": "format"})
    def batch_process(operation, layers=None, distance=None, crs=None, path=None, format="gpkg"):
        from qgis.core import QgsCoordinateReferenceSystem
        op = normalize(str(operation or ""))
        op = {"reproyectar": "reproject", "exportar": "export", "areas": "areas", "area": "areas",
              "reparar": "fix", "revisar": "check", "corregir": "fix"}.get(op, op)
        if op == "areas":
            msgs = [polygon_areas(l.id())["message"] for l in _targets(layers, QgsWkbTypes.PolygonGeometry)]
            return {"message": " ".join(msgs)}
        if op == "check":
            lines, total = [], 0
            for l in _targets(layers):
                bad = 0
                for f in l.getFeatures():
                    g = f.geometry()
                    if g is None or g.isNull():
                        continue
                    if not g.isGeosValid():
                        bad += 1
                total += bad
                if bad:
                    lines.append("%s: %d inválidas" % (l.name(), bad))
            return {"message": ("Revisé %d capas: %s. Pídeme «repara las geometrías de todas las capas» o usa "
                                "«corrige la topología» por capa." % (len(_targets(layers)), "; ".join(lines)))
                    if total else "Revisé %d capas: ninguna geometría inválida." % len(_targets(layers))}
        if op == "export":
            fmt = normalize(str(format or "gpkg"))
            tl = _targets(layers)
            vec = [l for l in tl if isinstance(l, QgsVectorLayer)]
            if fmt.startswith("gpkg") and not (path and os.path.isdir(path)):
                out = path or os.path.join(project().readEntry("owen", "output_folder", "")[0] or
                                           project().homePath() or os.path.expanduser("~"), "capas_proyecto.gpkg")
                if not out.lower().endswith(".gpkg"):
                    out += ".gpkg"
                rkit.run("native:package", {"LAYERS": vec, "OUTPUT": out, "OVERWRITE": True,
                                            "SAVE_STYLES": True, "SAVE_METADATA": False, "SELECTED_FEATURES_ONLY": False})
                skipped = len(tl) - len(vec)
                msg = "Exporté %d capas vectoriales a un solo GeoPackage con sus estilos: %s." % (len(vec), out)
                if skipped:
                    msg += " Los %d rásters no van en el paquete." % skipped
                return {"message": msg, "path": out}
            folder = path or project().readEntry("owen", "output_folder", "")[0] or project().homePath()
            os.makedirs(folder, exist_ok=True)
            done = []
            for l in vec:
                r = reg.execute("export_layer", {"layer": l.id(), "format": fmt[:7] or "gpkg",
                                                 "path": os.path.join(folder, re.sub(r"[^\w\-]+", "_", l.name())),
                                                 "overwrite": True, "add_to_project": False})
                done.append(l.name())
            return {"message": "Exporté %d capas a %s en %s: %s." % (len(done), fmt, folder, ", ".join(done))}
        group = {"buffer": "Buffers %s" % (distance or ""), "reproject": "Reproyectadas %s" % (crs or ""),
                 "fix": "Geometrías reparadas"}.get(op)
        if not group:
            raise ToolError("No conozco la operación '%s'." % operation)
        tl = _targets(layers, raster_ok=(op == "reproject"))
        done, notes = [], []
        for l in tl:
            if op == "buffer":
                if distance is None:
                    raise ToolError("¿De cuántos metros el buffer?")
                src = l
                if l.crs().isGeographic():
                    c = l.extent().center()
                    zone = int((c.x() + 180) // 6) + 1
                    utm = "EPSG:%d" % ((32600 if c.y() >= 0 else 32700) + zone)
                    src = rkit.run("native:reprojectlayer", {"INPUT": l, "TARGET_CRS": QgsCoordinateReferenceSystem(utm),
                                                             "OUTPUT": "memory:"})["OUTPUT"]
                    notes.append((l.name(), utm))
                out = rkit.run("native:buffer", {"INPUT": src, "DISTANCE": float(distance), "SEGMENTS": 16,
                                                 "DISSOLVE": False, "OUTPUT": "memory:"})["OUTPUT"]
                out.setName("Buffer %g m %s" % (float(distance), l.name()))
            elif op == "reproject":
                if not crs:
                    raise ToolError("¿A qué SRC? (p. ej. EPSG:32614)")
                m = re.search(r"(\d{4,6})", str(crs))
                target = QgsCoordinateReferenceSystem("EPSG:%s" % m.group(1)) if m else QgsCoordinateReferenceSystem(crs)
                if not target.isValid():
                    raise ToolError("No reconozco el SRC '%s'." % crs)
                if isinstance(l, QgsRasterLayer):
                    p = rkit.out_path("%s %s" % (l.name(), target.authid()))
                    rkit.run("gdal:warpreproject", {"INPUT": l, "TARGET_CRS": target, "RESAMPLING": 0, "OUTPUT": p})
                    out = QgsRasterLayer(p, "%s (%s)" % (l.name(), target.authid()))
                else:
                    out = rkit.run("native:reprojectlayer", {"INPUT": l, "TARGET_CRS": target,
                                                             "OUTPUT": "memory:"})["OUTPUT"]
                    out.setName("%s (%s)" % (l.name(), target.authid()))
                    try:
                        out.setRenderer(l.renderer().clone())
                    except Exception:  # noqa: BLE001
                        pass
            else:  # fix
                out = rkit.run("native:fixgeometries", {"INPUT": l, "OUTPUT": "memory:"})["OUTPUT"]
                out.setName("%s (reparada)" % l.name())
            _add(out, group=group)
            done.append(out.name())
        head = {"buffer": "Hice buffers de %s m de %d capas en el grupo '%s'." % (distance, len(done), group),
                "reproject": "Reproyecté %d capas a %s en el grupo '%s'." % (len(done), crs, group),
                "fix": "Reparé las geometrías de %d capas en el grupo '%s'." % (len(done), group)}[op]
        extra = "".join(" La capa '%s' estaba en grados: la pasé a %s." % n for n in notes)
        return {"message": "%s%s Las originales no cambiaron." % (head, extra), "layers": done}

    # ------------------------------------------------------------------ scripts de PyQGIS
    SCRIPTS = {
        "cargar": ("carga todas las capas de una carpeta", '''import os
from qgis.core import QgsProject, QgsVectorLayer, QgsRasterLayer

CARPETA = r"{folder}"
VECTORES = (".shp", ".gpkg", ".geojson", ".kml")
RASTERS = (".tif", ".tiff", ".img", ".asc")

grupo = QgsProject.instance().layerTreeRoot().addGroup(os.path.basename(CARPETA))
for raiz, _carpetas, archivos in os.walk(CARPETA):
    for nombre in sorted(archivos):
        ruta = os.path.join(raiz, nombre)
        base, ext = os.path.splitext(nombre)
        if ext.lower() in VECTORES:
            capa = QgsVectorLayer(ruta, base, "ogr")
        elif ext.lower() in RASTERS:
            capa = QgsRasterLayer(ruta, base)
        else:
            continue
        if capa.isValid():
            QgsProject.instance().addMapLayer(capa, False)
            grupo.addLayer(capa)
            print("Cargada:", base)
        else:
            print("No se pudo abrir:", ruta)
'''),
        "buffer": ("genera buffers de varias capas", '''import processing
from qgis.core import QgsProject

DISTANCIA = {distance}          # en las unidades del SRC de cada capa (metros si está en UTM)
CAPAS = {layers}  # nombres de las capas

for nombre in CAPAS:
    capa = QgsProject.instance().mapLayersByName(nombre)[0]
    res = processing.run("native:buffer", {{"INPUT": capa, "DISTANCE": DISTANCIA, "SEGMENTS": 16,
                                           "DISSOLVE": False, "OUTPUT": "memory:"}})
    salida = res["OUTPUT"]
    salida.setName("Buffer %s %s" % (DISTANCIA, nombre))
    QgsProject.instance().addMapLayer(salida)
    print(salida.name(), salida.featureCount(), "entidades")
'''),
        "areas": ("calcula el área de todos los polígonos", '''from qgis.core import (QgsProject, QgsVectorLayer, QgsWkbTypes, QgsDistanceArea, QgsField)
from qgis.PyQt.QtCore import QMetaType   # en QGIS 3 usa: from qgis.PyQt.QtCore import QVariant

d = QgsDistanceArea()
d.setEllipsoid("EPSG:7019")              # GRS80: áreas elipsoidales, correctas aunque la capa esté en grados

for capa in QgsProject.instance().mapLayers().values():
    if not isinstance(capa, QgsVectorLayer) or capa.geometryType() != QgsWkbTypes.PolygonGeometry:
        continue
    d.setSourceCrs(capa.crs(), QgsProject.instance().transformContext())
    pr = capa.dataProvider()
    if capa.fields().indexOf("area_ha") < 0:
        pr.addAttributes([QgsField("area_ha", QMetaType.Type.Double)])
        capa.updateFields()
    i = capa.fields().indexOf("area_ha")
    cambios = {{f.id(): {{i: d.measureArea(f.geometry()) / 10000}} for f in capa.getFeatures()}}
    pr.changeAttributeValues(cambios)
    total = sum(v[i] for v in cambios.values())
    print("%s: %d polígonos, %.2f ha" % (capa.name(), len(cambios), total))
'''),
        "reproyectar": ("reproyecta todas las capas", '''import processing
from qgis.core import QgsProject, QgsVectorLayer, QgsRasterLayer, QgsCoordinateReferenceSystem

DESTINO = QgsCoordinateReferenceSystem("{crs}")
grupo = QgsProject.instance().layerTreeRoot().addGroup("Reproyectadas " + DESTINO.authid())

for capa in list(QgsProject.instance().mapLayers().values()):
    if isinstance(capa, QgsVectorLayer):
        res = processing.run("native:reprojectlayer", {{"INPUT": capa, "TARGET_CRS": DESTINO, "OUTPUT": "memory:"}})
        nueva = res["OUTPUT"]
    elif isinstance(capa, QgsRasterLayer) and capa.providerType() == "gdal":
        res = processing.run("gdal:warpreproject", {{"INPUT": capa, "TARGET_CRS": DESTINO,
                                                     "OUTPUT": "TEMPORARY_OUTPUT"}})
        nueva = QgsRasterLayer(res["OUTPUT"], capa.name())
    else:
        continue
    nueva.setName("%s (%s)" % (capa.name(), DESTINO.authid()))
    QgsProject.instance().addMapLayer(nueva, False)
    grupo.addLayer(nueva)
    print("Reproyectada:", nueva.name())
'''),
        "geopackage": ("exporta todas las capas a un GeoPackage", '''import processing
from qgis.core import QgsProject, QgsVectorLayer

SALIDA = r"{gpkg}"
capas = [c for c in QgsProject.instance().mapLayers().values() if isinstance(c, QgsVectorLayer)]
processing.run("native:package", {{"LAYERS": capas, "OUTPUT": SALIDA, "OVERWRITE": True,
                                   "SAVE_STYLES": True, "SAVE_METADATA": True}})
print("Exportadas %d capas a %s" % (len(capas), SALIDA))
'''),
        "geometria": ("busca errores de geometría en todas las capas", '''from qgis.core import QgsProject, QgsVectorLayer, QgsGeometry

for capa in QgsProject.instance().mapLayers().values():
    if not isinstance(capa, QgsVectorLayer) or not capa.isSpatial():
        continue
    malas = []
    for f in capa.getFeatures():
        g = f.geometry()
        if g.isNull():
            continue
        errores = g.validateGeometry()
        if errores:
            malas.append(f.id())
            print("%s · id %d: %s" % (capa.name(), f.id(), errores[0].what()))
    capa.selectByIds(malas)
    print("%s: %d geometrías con errores (seleccionadas)" % (capa.name(), len(malas)))
'''),
        "atlas": ("exporta un mapa en PDF por cada entidad (atlas)", '''import os
from qgis.core import QgsProject, QgsLayoutExporter

LAYOUT = "{layout}"         # layout que ya tiene el atlas configurado
CARPETA = r"{folder}"

layout = QgsProject.instance().layoutManager().layoutByName(LAYOUT)
atlas = layout.atlas()
os.makedirs(CARPETA, exist_ok=True)
ajustes = QgsLayoutExporter.PdfExportSettings()
ajustes.dpi = 300
resultado = QgsLayoutExporter.exportToPdfs(atlas, os.path.join(CARPETA, "mapa"), ajustes)
print("Listo:", resultado)
'''),
        "cadena": ("encadena varios algoritmos (análisis completo sin intervención)", '''import processing
from qgis.core import QgsProject

proyecto = QgsProject.instance()
mde = proyecto.mapLayersByName("{dem}")[0]

# 1) pendiente
pend = processing.run("native:slope", {{"INPUT": mde, "Z_FACTOR": 1, "OUTPUT": "TEMPORARY_OUTPUT"}})["OUTPUT"]
# 2) zonas con pendiente mayor a 25° (1 = sí, 0 = no)
alta = processing.run("gdal:rastercalculator", {{"INPUT_A": pend, "BAND_A": 1, "FORMULA": "A > 25",
                                               "RTYPE": 0, "OUTPUT": "TEMPORARY_OUTPUT"}})["OUTPUT"]
# 3) a polígonos
pol = processing.run("gdal:polygonize", {{"INPUT": alta, "BAND": 1, "FIELD": "alta",
                                        "OUTPUT": "TEMPORARY_OUTPUT"}})["OUTPUT"]
# 4) solo las zonas con valor 1 y su área
sel = processing.run("native:extractbyattribute", {{"INPUT": pol, "FIELD": "alta", "OPERATOR": 0, "VALUE": "1",
                                                  "OUTPUT": "memory:"}})["OUTPUT"]
sel.setName("Pendiente mayor a 25 grados")
proyecto.addMapLayer(sel)
print("Polígonos:", sel.featureCount())
'''),
    }
    SCRIPT_WORDS = [("cargar", ("carga", "cargue", "load", "carpeta")), ("buffer", ("buffer", "area de influencia")),
                    ("areas", ("area", "superficie")), ("reproyectar", ("reproyect", "reproject", "epsg", "src")),
                    ("geopackage", ("geopackage", "gpkg", "exporta")), ("geometria", ("geometr", "error", "valid")),
                    ("atlas", ("pdf", "atlas", "cada municipio", "por cada")),
                    ("cadena", ("encaden", "cadena", "sin intervencion", "automat", "completo", "chain"))]

    @reg.tool("write_pyqgis_script",
              "Escribe un script de PyQGIS comentado, listo para la Consola de Python de QGIS, para automatizar una "
              "tarea: cargar todas las capas de una carpeta, buffers en lote, calcular áreas de todos los "
              "polígonos, reproyectar todas las capas, exportar todo a GeoPackage, buscar errores de geometría, "
              "PDF por entidad (atlas) o un análisis encadenado. Lo guarda en un .py y lo muestra.",
              [Param("task", "string", "qué debe hacer el script"),
               Param("folder", "string", "carpeta de datos o de salida", required=False),
               Param("distance", "number", "distancia (buffers)", required=False),
               Param("crs", "string", "SRC destino", required=False),
               Param("layers", "array", "capas que usa", required=False)],
              risk=RISK_EDIT, aliases={"tarea": "task", "description": "task", "carpeta": "folder", "path": "folder",
                                       "distancia": "distance", "epsg": "crs", "capas": "layers"})
    def write_pyqgis_script(task, folder=None, distance=None, crs=None, layers=None):
        t = normalize(str(task or ""))
        key = next((k for k, words in SCRIPT_WORDS if any(w in t for w in words)), None)
        if not key:
            raise ToolError("Tengo plantillas para: %s. ¿Cuál quieres?" % "; ".join(v[0] for v in SCRIPTS.values()))
        if key == "areas" and "buffer" in t:
            key = "buffer"
        desc, tpl = SCRIPTS[key]
        out_dir = project().readEntry("owen", "output_folder", "")[0] or project().homePath() or \
            os.path.join(os.path.expanduser("~"), "Documents")
        lyr_names = layers if isinstance(layers, list) else [x.strip() for x in re.split(r",|;| y ", str(layers or ""))
                                                             if x.strip()]
        if not lyr_names:
            lyr_names = [l.name() for l in project().mapLayers().values() if isinstance(l, QgsVectorLayer)][:3]
        rs = [l.name() for l in project().mapLayers().values() if isinstance(l, QgsRasterLayer) and l.bandCount() == 1]
        dem = next((n for n in rs if re.search(r"\b(mde|dem|mdt|elev|srtm|alos)", normalize(n))), rs[0] if rs else "mde")
        layout = next((l.name() for l in project().layoutManager().layouts()), "Mapa")
        m = re.search(r"(\d{4,6})", str(crs or ""))
        code = tpl.format(folder=folder or out_dir, distance=distance or 500, layers=repr(lyr_names),
                          crs="EPSG:%s" % m.group(1) if m else (crs or "EPSG:32614"),
                          gpkg=os.path.join(folder or out_dir, "capas_proyecto.gpkg"), layout=layout, dem=dem)
        header = "# Script de PyQGIS generado por Owen: %s.\n# Ábrelo en QGIS: Complementos › Consola de Python › " \
                 "Mostrar editor › Abrir, y pulsa Ejecutar.\n\n" % desc
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "owen_%s.py" % key)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(header + code)
        return {"message": "Escribí el script «%s» en %s. Ábrelo en la Consola de Python (Mostrar editor › Abrir) y "
                           "ejecútalo; revisa las variables en MAYÚSCULAS del inicio.\n\n```python\n%s```" % (
                               desc, path, code), "path": path}

    # ------------------------------------------------------------------ PostGIS
    def _pg(connection):
        from qgis.core import QgsProviderRegistry
        md = QgsProviderRegistry.instance().providerMetadata("postgres")
        conns = md.connections() if md else {}
        from ..core.data_access import connection_name
        try:
            name = connection_name(conns, connection)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        return conns[name], name

    @reg.tool("import_to_postgis",
              "Importa una capa (shp, gpkg o del proyecto) a una base PostgreSQL/PostGIS de una conexión guardada en "
              "QGIS, con índice espacial, y la carga desde la base para verificarla.",
              [Param("layer", "string", "capa a importar"),
               Param("connection", "string", "conexión de PostgreSQL (vacío = la única)", required=False),
               Param("schema", "string", "esquema", required=False, default="public"),
               Param("table", "string", "nombre de la tabla (vacío = el de la capa)", required=False),
               Param("overwrite", "boolean", "reemplazar si existe", required=False, default=False)],
              risk=RISK_EDIT, aliases={"conexion": "connection", "database": "connection", "base": "connection",
                                       "esquema": "schema", "tabla": "table", "sobrescribir": "overwrite"})
    def import_to_postgis(layer, connection=None, schema="public", table=None, overwrite=False):
        from qgis.core import QgsApplication
        lyr = _vector(layer)
        conn, cname = _pg(connection)
        tbl = table or re.sub(r"[^a-z0-9_]+", "_", normalize(lyr.name())).strip("_") or "capa"
        alg = next((a for a in ("native:importintopostgis", "qgis:importintopostgis")
                    if QgsApplication.processingRegistry().algorithmById(a)), None)
        if not alg:
            raise ToolError("Este QGIS no tiene el algoritmo «Exportar a PostgreSQL».")
        rkit.run(alg, {"INPUT": lyr, "DATABASE": cname, "SCHEMA": schema or "public", "TABLENAME": tbl,
                       "PRIMARY_KEY": "id", "GEOMETRY_COLUMN": "geom", "ENCODING": "UTF-8",
                       "OVERWRITE": bool(overwrite), "CREATEINDEX": True, "LOWERCASE_NAMES": True,
                       "DROP_STRING_LENGTH": False, "FORCE_SINGLEPART": False})
        uri = conn.tableUri(schema or "public", tbl)
        pl = QgsVectorLayer(uri, "%s (PostGIS)" % tbl, "postgres")
        msg = "Importé '%s' a PostGIS: tabla %s.%s en la conexión '%s', con clave primaria id, geometría geom e índice " \
              "espacial GIST." % (lyr.name(), schema or "public", tbl, cname)
        if pl.isValid():
            _add(pl, mark=False)
            msg += " La cargué desde la base para verificarla: %d registros (el original tiene %d)." % (
                pl.featureCount(), lyr.featureCount())
        return {"message": msg, "layers": [pl.name()] if pl.isValid() else []}

    @reg.tool("run_postgis_sql",
              "Ejecuta SQL en una base PostgreSQL/PostGIS de una conexión guardada: CREATE TABLE con geometría, "
              "CREATE INDEX … USING GIST, UPDATE, ALTER, consultas con ST_Intersects, ST_Area, ST_Buffer, "
              "ST_IsValid, ST_MakeValid… Si es un SELECT con geometría, lo carga como capa; si no, da las primeras "
              "filas o cuántas cambiaron. Siempre pide confirmación antes de modificar la base.",
              [Param("sql", "string", "sentencia SQL"),
               Param("connection", "string", "conexión (vacío = la única)", required=False),
               Param("name", "string", "nombre de la capa si el resultado tiene geometría", required=False)],
              risk=RISK_EDIT, aliases={"query": "sql", "consulta": "sql", "conexion": "connection",
                                       "nombre": "name"})
    def run_postgis_sql(sql, connection=None, name=None):
        conn, cname = _pg(connection)
        q = str(sql or "").strip().rstrip(";")
        if not q:
            raise ToolError("¿Qué SQL ejecuto?")
        is_select = re.match(r"(?is)^\s*(with\b.*?\)\s*)?select\b", q) is not None
        if is_select and re.search(r"(?i)\bgeom\b|st_\w+\s*\(.*\)\s+as\s+geom|\bthe_geom\b|\bwkb_geometry\b", q):
            gcol = "geom"
            m = re.search(r"(?i)\bas\s+(geom\w*|the_geom|wkb_geometry)\b", q)
            if m:
                gcol = m.group(1)
            try:
                from qgis.core import QgsAbstractDatabaseProviderConnection
                opts = QgsAbstractDatabaseProviderConnection.SqlVectorLayerOptions()
            except (ImportError, AttributeError):
                opts = None
            if opts is not None:
                opts.sql = q
                opts.geometryColumn = gcol
                opts.layerName = name or "Consulta PostGIS"
                pk = re.search(r"(?i)\b(gid|id|fid|ogc_fid)\b", q)
                if pk:
                    opts.primaryKeyColumns = [pk.group(1)]
                lyr = conn.createSqlVectorLayer(opts)
            else:
                lyr = None
            if lyr is not None and lyr.isValid():
                _add(lyr)
                return {"message": "Ejecuté la consulta en '%s' y la cargué como capa '%s' (%d registros; se lee de "
                                   "la base cada vez)." % (cname, lyr.name(), lyr.featureCount()),
                        "layers": [lyr.name()]}
        try:
            # la consulta la revisó y confirmó el usuario (check_select)
            res = conn.executeSql(q if not is_select else "SELECT * FROM (%s) AS q LIMIT 20" % q)  # nosec B608
        except Exception as exc:  # noqa: BLE001
            raise ToolError("PostgreSQL respondió: %s" % str(exc)[:400])
        if is_select:
            rows = res or []
            return {"message": "Resultado en '%s' (primeras %d filas): %s" % (
                cname, len(rows), " | ".join(", ".join(str(v) for v in r) for r in rows[:20]) or "sin filas")}
        verb = (re.match(r"\s*(\w+)", q).group(1) or "").upper()
        return {"message": "Ejecuté %s en '%s' sin errores. Para verificarlo desde QGIS, recarga la capa o "
                           "pídeme una consulta SELECT; en PostgreSQL (pgAdmin/psql) verás el mismo cambio." % (
                               verb, cname)}

    return reg
