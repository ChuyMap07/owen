"""Geoprocesos y terreno con parámetros sencillos.

Cada herramienta envuelve un algoritmo de Processing (buffer, recorte, disolver, pendiente…) para que el modelo no
tenga que acertar ids de algoritmos ni nombres de parámetros. Resuelven lo que un modelo pequeño suele olvidar:

* distancias en metros aunque la capa esté en grados (se trabaja sobre una copia en UTM);
* el papel de cada capa (puntos y polígonos al revés se corrigen solos);
* recortar un ráster o una capa vectorial con la misma herramienta, también por la vista actual del mapa;
* pendiente y sombreado correctos sobre un MDE en grados (factor de escala de GDAL).

Todas crean capas temporales nuevas y se pueden deshacer; la capa original no cambia.
"""

import math
import re

from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject, QgsRasterLayer,
                       QgsRectangle, QgsVectorLayer, QgsWkbTypes)

from ..core.text import normalize
from .registry import RISK_EDIT, Param, ToolError

#: metros por grado en el ecuador: factor de escala de GDAL para pendiente/sombreado de un MDE en grados
GDAL_DEGREE_SCALE = 111120
UNITS_TO_M = {"m": 1.0, "metro": 1.0, "metros": 1.0, "mts": 1.0, "mt": 1.0, "km": 1000.0, "kms": 1000.0,
              "kilometro": 1000.0, "kilometros": 1000.0, "mi": 1609.344, "milla": 1609.344, "millas": 1609.344,
              "ft": 0.3048, "pie": 0.3048, "pies": 0.3048}
CRS_NAMES = {
    "wgs84": "EPSG:4326", "wgs 84": "EPSG:4326", "geograficas": "EPSG:4326", "lat lon": "EPSG:4326",
    "web mercator": "EPSG:3857", "pseudo mercator": "EPSG:3857", "google": "EPSG:3857",
    "inegi": "EPSG:6372", "lcc": "EPSG:6372", "ccl": "EPSG:6372", "conica conforme de lambert": "EPSG:6372",
    "lambert": "EPSG:6372", "mexico itrf2008 lcc": "EPSG:6372", "itrf2008": "EPSG:6372",
}
PREDICATES = {"intersecta": 0, "intersects": 0, "toca": 3, "touches": 3, "dentro": 5, "within": 5,
              "contiene": 1, "contains": 1, "igual": 2, "equals": 2, "superpone": 4, "overlaps": 4,
              "cruza": 6, "crosses": 6}
VIEW_WORDS = ("vista", "vista actual", "pantalla", "extension actual", "lo que se ve", "encuadre", "canvas", "lienzo")


def utm_for(layer):
    """Zona UTM (authid WGS84) del centro de una capa, en cualquier SRC."""
    center = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"),
                                    QgsProject.instance()).transform(layer.extent().center())
    zone = int((center.x() + 180) // 6) + 1
    return "EPSG:%d" % ((32600 if center.y() >= 0 else 32700) + min(max(zone, 1), 60))


def parse_crs(value, layer=None):
    """'EPSG:6372', '6372', 'UTM 14N', 'utm' (zona automática), 'wgs84', 'web mercator', 'inegi'…"""
    text = normalize(str(value or ""))
    if not text:
        raise ToolError("Indica el SRC de destino, p. ej. EPSG:6372 o UTM 14N.")
    if text in CRS_NAMES:
        return QgsCoordinateReferenceSystem(CRS_NAMES[text])
    m = re.fullmatch(r"(?:epsg\s*:?\s*)?(\d{4,6})", text)
    if m:
        crs = QgsCoordinateReferenceSystem("EPSG:" + m.group(1))
    else:
        m = re.search(r"\butm\s*(?:zona\s*)?(\d{1,2})\s*([ns]|norte|sur)?\b", text)
        if m:
            zone, hemi = int(m.group(1)), (m.group(2) or "n")[0]
            crs = QgsCoordinateReferenceSystem("EPSG:%d" % ((32700 if hemi == "s" else 32600) + zone))
        elif text == "utm" and layer is not None:
            crs = QgsCoordinateReferenceSystem(utm_for(layer))
        else:
            crs = QgsCoordinateReferenceSystem(str(value))
    if not crs.isValid():
        raise ToolError("No reconozco el SRC '%s'. Usa un código como EPSG:6372 o 'UTM 14N'." % value)
    return crs


def meters(distance, unit):
    try:
        value = float(str(distance).replace(",", "."))
    except (TypeError, ValueError):
        raise ToolError("La distancia '%s' no es un número." % distance)
    if value <= 0:
        raise ToolError("La distancia debe ser mayor que cero.")
    factor = UNITS_TO_M.get(normalize(str(unit or "m")).rstrip("."))
    if factor is None:
        raise ToolError("Unidad desconocida '%s'. Usa m, km o millas." % unit)
    return value * factor


def is_view(text):
    return normalize(str(text or "")) in VIEW_WORDS


def register(qtools):
    reg = qtools.registry

    def _vector(ref):
        return qtools.resolve_layer(ref, vector=True)

    def _raster(ref):
        lyr = qtools.resolve_layer(ref)
        if not isinstance(lyr, QgsRasterLayer):
            raise ToolError("'%s' no es una capa ráster (un MDE)." % lyr.name())
        return lyr

    def _geom(lyr):
        return QgsWkbTypes.geometryType(lyr.wkbType())

    def _is_points(lyr):
        return _geom(lyr) == QgsWkbTypes.PointGeometry

    def _is_polygons(lyr):
        return _geom(lyr) == QgsWkbTypes.PolygonGeometry

    def _run(algorithm, parameters, output_name, message):
        note = ""
        try:
            result = reg.execute("run_processing", {"algorithm": algorithm, "parameters": parameters,
                                                    "output_name": output_name})
        except ToolError as exc:
            # Geometrías inválidas (moños, autointersecciones): se reparan en memoria y se reintenta.
            if not re.search(r"GEOS|inv[aá]lid|invalid|TopologyException|self-intersection", str(exc), re.I):
                raise
            import processing
            fixed = dict(parameters)
            for key in ("INPUT", "OVERLAY", "JOIN", "INTERSECT", "MASK", "LINES"):
                v = fixed.get(key)
                if isinstance(v, QgsVectorLayer) or (isinstance(v, str) and v):
                    try:
                        fixed[key] = processing.run("native:fixgeometries", {"INPUT": v,
                                                                             "OUTPUT": "memory:"})["OUTPUT"]
                    except Exception:  # noqa: BLE001
                        pass
            result = reg.execute("run_processing", {"algorithm": algorithm, "parameters": fixed,
                                                    "output_name": output_name})
            note = (" Nota: había geometrías inválidas; las reparé en una copia temporal (las capas originales no "
                    "cambiaron). Para corregirlas de fondo: «corrige la topología de …».")
        names = result.get("layers") or []
        result["message"] = message % {"out": ", ".join("'%s'" % n for n in names) or "una capa temporal"} + note
        return result

    def _new_layer(result):
        names = result.get("layers") or []
        found = QgsProject.instance().mapLayersByName(names[0]) if names else []
        ids = [l.id() for l in found]
        for lid in reversed(getattr(qtools, "result_order", [])):   # con nombres repetidos, la más nueva
            if lid in ids:
                return QgsProject.instance().mapLayer(lid)
        return found[-1] if found else None

    def _in_meters(lyr):
        """La capa lista para medir en metros: ella misma si su SRC es proyectado, si no una copia en UTM."""
        if not lyr.crs().isGeographic():
            return lyr, None
        import processing
        target = utm_for(lyr)
        out = processing.run("native:reprojectlayer", {"INPUT": lyr, "TARGET_CRS": target,
                                                       "OUTPUT": "TEMPORARY_OUTPUT"})["OUTPUT"]
        if isinstance(out, str):
            out = QgsVectorLayer(out, lyr.name(), "ogr")
        if out is None or not out.isValid():
            raise ToolError("No pude reproyectar '%s' a %s para medir en metros." % (lyr.name(), target))
        from . import background
        background.record("native:reprojectlayer", "Reproyectar capa", {"INPUT": lyr, "TARGET_CRS": target},
                          {"OUTPUT": out})
        return out, target

    def _map_units_per_meter(crs):
        from qgis.core import Qgis, QgsUnitTypes
        try:
            return QgsUnitTypes.fromUnitToUnitFactor(Qgis.DistanceUnit.Meters, crs.mapUnits())
        except Exception:  # noqa: BLE001
            return 1.0

    # ------------------------------------------------------------------ vectorial
    @reg.tool("buffer_layer",
              "Área de influencia (buffer) alrededor de las entidades de una capa, a una distancia en metros o "
              "kilómetros. Si la capa está en grados la mide sobre una copia en UTM. Crea una capa nueva.",
              [Param("layer", "string", "capa de entrada"),
               Param("distance", "number", "distancia"),
               Param("unit", "string", "m, km o millas", required=False, default="m"),
               Param("dissolve", "boolean", "unir todas las áreas en una", required=False, default=False)],
              risk=RISK_EDIT, aliases={"input": "layer", "capa": "layer", "distancia": "distance", "radio": "distance",
                                       "radius": "distance", "unidad": "unit", "units": "unit",
                                       "disolver": "dissolve"})
    def buffer_layer(layer, distance, unit="m", dissolve=False):
        lyr = _vector(layer)
        dist_m = meters(distance, unit)
        source, utm = _in_meters(lyr)
        dist = dist_m * _map_units_per_meter(source.crs())
        label = ("%g km" % (dist_m / 1000.0)) if dist_m >= 1000 and dist_m % 100 == 0 else "%g m" % dist_m
        note = " (medido en %s porque '%s' está en grados)" % (utm, lyr.name()) if utm else ""
        return _run("native:buffer", {"INPUT": source, "DISTANCE": dist, "SEGMENTS": 8, "DISSOLVE": bool(dissolve)},
                    "Buffer %s %s" % (label, lyr.name()),
                    "Creé el buffer de %s alrededor de '%s'%s: %%(out)s." % (label, lyr.name(), note))

    @reg.tool("clip_layer",
              "Recorta una capa vectorial o un ráster (MDE, imagen) con el contorno de una capa de polígonos, o con "
              "la vista actual del mapa (mask='vista'). Crea una capa nueva.",
              [Param("layer", "string", "capa a recortar (vectorial o ráster)"),
               Param("mask", "string", "capa de polígonos que recorta, o 'vista' para la extensión actual del mapa"),
               Param("where", "string", "sólo algunas entidades de la máscara: un valor (p. ej. '003', 'Ixtlán'), "
                                        "una expresión (\"CVE_MUN\" = '003') o 'seleccion' (las seleccionadas); "
                                        "vacío = toda la capa", required=False),
               Param("by_extent", "boolean", "recortar con el rectángulo (extensión) de la máscara en vez de su "
                                             "contorno; sirve con cualquier capa, también ráster", required=False)],
              risk=RISK_EDIT, aliases={"input": "layer", "overlay": "mask", "con": "mask", "mascara": "mask",
                                       "clip": "mask", "recorte": "mask", "capa": "layer", "feature": "where",
                                       "entidad": "where", "value": "where", "valor": "where",
                                       "expression": "where", "filtro": "where", "filter": "where",
                                       "extension": "by_extent", "extent": "by_extent", "rectangulo": "by_extent",
                                       "only_selected": "where"})
    def clip_layer(layer, mask, where=None, by_extent=False):
        target = qtools.resolve_layer(layer)
        if where is True or normalize(str(where or "")) in ("true", "seleccion", "seleccionadas", "seleccionados",
                                                             "selected", "la seleccion"):
            where = "__seleccion__"
        if by_extent and not is_view(mask):
            other = qtools.resolve_layer(mask)
            if where == "__seleccion__" and isinstance(other, QgsVectorLayer) and other.selectedFeatureCount():
                rect = other.boundingBoxOfSelected()
            else:
                rect = other.extent()
            ext = QgsCoordinateTransform(other.crs(), target.crs(), QgsProject.instance()).transformBoundingBox(rect)
            ext = ext.intersect(target.extent())
            if ext.isEmpty():
                raise ToolError("'%s' y '%s' no se traslapan." % (target.name(), other.name()))
            box = "%f,%f,%f,%f [%s]" % (ext.xMinimum(), ext.xMaximum(), ext.yMinimum(), ext.yMaximum(),
                                         target.crs().authid())
            name = "%s recortado a la extensión de %s" % (target.name(), other.name())
            msg = "Recorté '%s' al rectángulo (extensión) de '%s': %%(out)s." % (target.name(), other.name())
            if isinstance(target, QgsRasterLayer):
                return _run("gdal:cliprasterbyextent", {"INPUT": target, "PROJWIN": box}, name, msg)
            return _run("native:extractbyextent", {"INPUT": target, "EXTENT": box, "CLIP": True}, name, msg)
        if is_view(mask):
            extent = qtools.iface.mapCanvas().extent()
            canvas_crs = qtools.iface.mapCanvas().mapSettings().destinationCrs()
            extent = QgsCoordinateTransform(canvas_crs, target.crs(), QgsProject.instance()).transformBoundingBox(
                QgsRectangle(extent))
            extent = extent.intersect(target.extent())   # la vista puede ser mayor que la capa
            if extent.isEmpty():
                raise ToolError("'%s' no se ve en la vista actual: acércate a la capa o usa otra máscara."
                                % target.name())
            if extent == target.extent() or extent.contains(target.extent()):
                raise ToolError("'%s' ya cabe completa en la vista; no hay nada que recortar. Acércate a la zona "
                                "que quieres conservar y vuelve a pedirlo." % target.name())
            box = "%f,%f,%f,%f [%s]" % (extent.xMinimum(), extent.xMaximum(), extent.yMinimum(),
                                         extent.yMaximum(), target.crs().authid())
            if isinstance(target, QgsRasterLayer):
                return _run("gdal:cliprasterbyextent", {"INPUT": target, "PROJWIN": box},
                            "%s recortado" % target.name(),
                            "Recorté '%s' a la vista actual del mapa: %%(out)s." % target.name())
            return _run("native:extractbyextent", {"INPUT": target, "EXTENT": box, "CLIP": True},
                        "%s recortado" % target.name(),
                        "Recorté '%s' a la vista actual del mapa: %%(out)s." % target.name())
        cutter = _vector(mask)
        if not _is_polygons(cutter):
            if not isinstance(target, QgsRasterLayer) and _is_polygons(target):
                target, cutter = cutter, target    # papeles al revés: recorta la capa que no es de polígonos
            else:
                raise ToolError("'%s' no es de polígonos: para recortar hace falta una capa de polígonos "
                                "(un contorno) o 'vista'." % cutter.name())
        label = cutter.name()
        if where == "__seleccion__":
            sel = list(cutter.getSelectedFeatures())
            if not sel:
                raise ToolError("No hay entidades seleccionadas en '%s'." % cutter.name())
            sub = QgsVectorLayer("%s?crs=%s" % (QgsWkbTypes.displayString(cutter.wkbType()), cutter.crs().authid()),
                                 "%s (selección)" % cutter.name(), "memory")
            sub.dataProvider().addAttributes(cutter.fields().toList())
            sub.updateFields()
            sub.dataProvider().addFeatures(sel)
            cutter, label = sub, "%d seleccionada(s) de %s" % (len(sel), cutter.name())
        elif where not in (None, ""):
            cutter, label = _mask_subset(cutter, str(where))
        name = "%s recortado por %s" % (target.name(), label)
        if isinstance(target, QgsRasterLayer):
            return _run("gdal:cliprasterbymasklayer", {"INPUT": target, "MASK": cutter, "CROP_TO_CUTLINE": True,
                                                        "KEEP_RESOLUTION": True}, name,
                        "Recorté el ráster '%s' con el contorno de '%s': %%(out)s." % (target.name(), label))
        return _run("native:clip", {"INPUT": target, "OVERLAY": cutter}, name,
                    "Recorté '%s' con el contorno de '%s': %%(out)s." % (target.name(), label))

    def _mask_subset(lyr, where):
        """Copia en memoria de las entidades de `lyr` que cumplen `where` (expresión o un valor de algún campo)."""
        from qgis.core import QgsExpression, QgsFeatureRequest
        feats, label = [], None
        expr = QgsExpression(where)
        if any(op in where for op in ("=", " like ", " LIKE ", " in ", " IN ", ">", "<")) and not expr.hasParserError():
            feats = list(lyr.getFeatures(QgsFeatureRequest(expr)))
            label = where
        if not feats:
            want = normalize(where.strip(" '\""))
            exact, partial = [], []
            for f in lyr.getFeatures():
                vals = [normalize(str(v)) for v in f.attributes() if v is not None and str(v) != "NULL"]
                if want in vals or (want.isdigit() and any(v.isdigit() and int(v) == int(want) for v in vals)):
                    exact.append(f)
                elif len(want) >= 4 and any(want in v for v in vals):
                    partial.append(f)
            feats = exact or partial
            label = "%s %s" % (lyr.name(), where.strip(" '\""))
        if not feats:
            raise ToolError("No encontré «%s» en '%s'. Revisa el valor o usa una expresión, p. ej. \"CAMPO\" = 'valor'."
                            % (where, lyr.name()))
        sub = QgsVectorLayer("%s?crs=%s" % (QgsWkbTypes.displayString(lyr.wkbType()), lyr.crs().authid()),
                             label, "memory")
        sub.dataProvider().addAttributes(lyr.fields().toList())
        sub.updateFields()
        sub.dataProvider().addFeatures(feats)
        return sub, label

    def _aggregate(lyr, field, sum_fields):
        """Disolver sumando campos (como «Agregar» de QGIS): una entidad por grupo con la suma de cada campo."""
        if isinstance(sum_fields, str):
            sum_fields = [x.strip() for x in re.split(r"[,;]| y ", sum_fields) if x.strip()]
        names = lyr.fields().names()
        group = None
        if field:
            group = next((n for n in names if normalize(n) == normalize(field)), None)
            if group is None:
                raise ToolError("'%s' no tiene el campo '%s'. Campos: %s" % (lyr.name(), field, ", ".join(names)))
        aggs = [{"aggregate": "first_value", "delimiter": ",", "input": '"%s"' % group, "length": 0,
                 "name": group, "precision": 0, "type": 10}] if group else []
        area = False
        for f in sum_fields:
            if normalize(f).replace(" ", "_") in ("area_km2", "area", "superficie", "km2"):
                area = True
                continue
            match = next((n for n in names if normalize(n) == normalize(f)), None)
            if match is None:
                raise ToolError("'%s' no tiene el campo '%s'. Campos: %s" % (lyr.name(), f, ", ".join(names)))
            aggs.append({"aggregate": "sum", "delimiter": ",", "input": '"%s"' % match, "length": 20,
                         "name": match, "precision": 3, "type": 6})
        if area:
            aggs.append({"aggregate": "sum", "delimiter": ",", "input": "round($area / 1000000, 3)", "length": 20,
                         "name": "area_km2", "precision": 3, "type": 6})
        params = {"INPUT": lyr, "GROUP_BY": ('"%s"' % group) if group else "NULL", "AGGREGATES": aggs}
        summed = ", ".join(a["name"] for a in aggs[1 if group else 0:])
        return _run("native:aggregate", params, "%s agregada" % lyr.name(),
                    "Agregué '%s' %s sumando %s: %%(out)s." % (
                        lyr.name(), ("por el campo '%s'" % group) if group else "en una sola entidad", summed))

    @reg.tool("dissolve_layer",
              "Disuelve una capa: une sus polígonos o líneas en uno solo, o en uno por cada valor de un campo "
              "(p. ej. municipios → estados con el campo de la clave estatal). Crea una capa nueva.",
              [Param("layer", "string", "capa de entrada"),
               Param("field", "string", "campo para agrupar (vacío = todo en una sola entidad)", required=False),
               Param("sum_fields", "array", "campos numéricos a sumar en cada grupo (p. ej. población); "
                     "'area_km2' suma el área", required=False)],
              risk=RISK_EDIT, aliases={"input": "layer", "campo": "field", "by": "field", "por": "field",
                                       "sum": "sum_fields", "sumar": "sum_fields", "suma": "sum_fields"})
    def dissolve_layer(layer, field=None, sum_fields=None):
        lyr = _vector(layer)
        if sum_fields:
            return _aggregate(lyr, field, sum_fields)
        params = {"INPUT": lyr}
        detail = "en una sola entidad"
        if field:
            names = lyr.fields().names()
            match = next((n for n in names if normalize(n) == normalize(field)), None)
            if match is None:
                raise ToolError("'%s' no tiene el campo '%s'. Campos: %s" % (lyr.name(), field, ", ".join(names)))
            params["FIELD"] = [match]
            detail = "por el campo '%s'" % match
        return _run("native:dissolve", params, "%s disuelta" % lyr.name(),
                    "Disolví '%s' %s: %%(out)s." % (lyr.name(), detail))

    @reg.tool("intersect_layers",
              "Intersección de dos capas: conserva solo las partes donde se superponen, con los atributos de "
              "ambas. Crea una capa nueva.",
              [Param("layer", "string", "capa de entrada"), Param("overlay", "string", "capa con la que se intersecta")],
              risk=RISK_EDIT, aliases={"input": "layer", "con": "overlay", "other": "overlay", "mask": "overlay"})
    def intersect_layers(layer, overlay):
        a, b = _vector(layer), _vector(overlay)
        line = QgsWkbTypes.LineGeometry
        if a.geometryType() == line and b.geometryType() == line:
            # Líneas con líneas: lo que se busca son los PUNTOS de cruce (ríos × carreteras = puentes).
            return _run("native:lineintersections", {"INPUT": a, "INTERSECT": b},
                        "Cruces %s × %s" % (a.name(), b.name()),
                        "Encontré los puntos donde '%s' cruza '%s': %%(out)s (una entidad por cruce, con los "
                        "atributos de ambas)." % (a.name(), b.name()))
        return _run("native:intersection", {"INPUT": a, "OVERLAY": b}, "%s ∩ %s" % (a.name(), b.name()),
                    "Intersequé '%s' con '%s': %%(out)s." % (a.name(), b.name()))

    @reg.tool("split_by_lines",
              "Corta (divide) polígonos o líneas con otra capa de líneas (p. ej. parcelas con ríos o caminos). "
              "Crea una capa nueva con las partes.",
              [Param("layer", "string", "capa a cortar (polígonos o líneas)"),
               Param("lines", "string", "capa de líneas que corta")],
              risk=RISK_EDIT, aliases={"input": "layer", "con": "lines", "cutter": "lines", "overlay": "lines",
                                       "lineas": "lines"})
    def split_by_lines(layer, lines):
        a, b = _vector(layer), _vector(lines)
        if _geom(b) != QgsWkbTypes.LineGeometry:
            if _geom(a) == QgsWkbTypes.LineGeometry:
                a, b = b, a
            else:
                raise ToolError("'%s' no es de líneas: para cortar hace falta una capa de líneas." % b.name())
        before = a.featureCount()
        res = _run("native:splitwithlines", {"INPUT": a, "LINES": b}, "%s cortado por %s" % (a.name(), b.name()),
                   "Corté '%s' con las líneas de '%s': %%(out)s." % (a.name(), b.name()))
        out = _new_layer(res)
        if out is not None:
            res["message"] += " (%d entidades → %d partes)" % (before, out.featureCount())
        return res

    @reg.tool("extract_by_location",
              "Crea una capa NUEVA con las entidades de una capa según su relación espacial con otra: dentro de, "
              "que intersectan, que tocan, fuera de… (p. ej. las escuelas dentro de la cuenca).",
              [Param("layer", "string", "capa de la que se extrae"),
               Param("other", "string", "capa de referencia"),
               Param("predicate", "string", "dentro, intersecta, toca, cruza, contiene, fuera", required=False,
                     default="intersecta")],
              risk=RISK_EDIT, aliases={"input": "layer", "other_layer": "other", "intersect": "other",
                                       "overlay": "other", "relacion": "predicate"})
    def extract_by_location(layer, other, predicate="intersecta"):
        a, b = _vector(layer), _vector(other)
        word = normalize(predicate or "intersecta").split()[0]
        outside = word.startswith(("fuera", "disjo", "afuera", "lejos"))
        # extractbylocation usa otra numeración que joinattributesbylocation
        sel = {"intersecta": 0, "intersects": 0, "contiene": 1, "contains": 1, "igual": 3, "equals": 3,
               "toca": 4, "touches": 4, "superpone": 5, "overlaps": 5, "dentro": 6, "within": 6, "cruza": 7,
               "crosses": 7}
        code = 2 if outside else sel.get(word, sel.get(word[:6]))
        if code is None:
            raise ToolError("Relación desconocida '%s'. Usa dentro, intersecta, toca, cruza, contiene o fuera."
                            % predicate)
        rel = "fuera de" if outside else {"dentro": "dentro de", "intersecta": "que tocan o cruzan"}.get(word, word)
        return _run("native:extractbylocation", {"INPUT": a, "INTERSECT": b, "PREDICATE": [code]},
                    "%s %s %s" % (a.name(), "fuera de" if outside else "en", b.name()),
                    "Extraje las entidades de '%s' %s '%s': %%(out)s." % (a.name(), rel, b.name()))

    @reg.tool("difference_layers",
              "Diferencia: quita de una capa las partes que caen dentro de otra (p. ej. el área del municipio fuera "
              "de las zonas protegidas). Crea una capa nueva.",
              [Param("layer", "string", "capa de la que se quita"), Param("overlay", "string", "capa que se quita")],
              risk=RISK_EDIT, aliases={"input": "layer", "other": "overlay", "mask": "overlay", "quitar": "overlay"})
    def difference_layers(layer, overlay):
        a, b = _vector(layer), _vector(overlay)
        if not _is_polygons(b):
            raise ToolError("'%s' no es de polígonos: la diferencia quita áreas, así que la segunda capa debe ser "
                            "de polígonos." % b.name())
        return _run("native:difference", {"INPUT": a, "OVERLAY": b}, "%s sin %s" % (a.name(), b.name()),
                    "Quité de '%s' lo que cae dentro de '%s': %%(out)s." % (a.name(), b.name()))

    @reg.tool("merge_layers",
              "Junta dos o más capas vectoriales del mismo tipo de geometría en una sola capa nueva (p. ej. las "
              "localidades de varios estados).",
              [Param("layers", "array", "capas a juntar (dos o más)")],
              risk=RISK_EDIT, aliases={"capas": "layers", "inputs": "layers", "layer": "layers"})
    def merge_layers(layers):
        if isinstance(layers, str):
            layers = [p.strip() for p in re.split(r",|\by\b", layers) if p.strip()]
        found = [_vector(ref) for ref in layers or []]
        if len(found) < 2:
            raise ToolError("Para juntar capas necesito al menos dos.")
        kinds = {_geom(l) for l in found}
        if len(kinds) > 1:
            raise ToolError("No puedo juntar capas de geometrías distintas (%s). Junta solo puntos con puntos, "
                            "líneas con líneas o polígonos con polígonos." % ", ".join(l.name() for l in found))
        return _run("native:mergevectorlayers", {"LAYERS": found, "CRS": found[0].crs()}, "Capas combinadas",
                    "Junté %s en %%(out)s." % ", ".join("'%s'" % l.name() for l in found))

    @reg.tool("reproject_layer",
              "Reproyecta (transforma) una capa vectorial o ráster a otro SRC y crea una copia: EPSG:6372, 'UTM 14N', "
              "'utm' (zona automática), 'wgs84'. Para corregir un SRC mal definido usa set_layer_crs.",
              [Param("layer", "string", "capa"), Param("crs", "string", "SRC de destino")],
              risk=RISK_EDIT, aliases={"input": "layer", "target_crs": "crs", "src": "crs", "epsg": "crs",
                                       "destino": "crs"})
    def reproject_layer(layer, crs):
        lyr = qtools.resolve_layer(layer)
        target = parse_crs(crs, lyr)
        if target == lyr.crs():
            return {"message": "'%s' ya está en %s; no hace falta reproyectarla." % (lyr.name(), target.authid())}
        name = "%s (%s)" % (lyr.name(), target.authid())
        if isinstance(lyr, QgsRasterLayer):
            continuous = "Float" in str(lyr.dataProvider().dataType(1))
            return _run("gdal:warpreproject", {"INPUT": lyr, "TARGET_CRS": target, "RESAMPLING": 1 if continuous else 0},
                        name, "Reproyecté el ráster '%s' a %s: %%(out)s." % (lyr.name(), target.authid()))
        return _run("native:reprojectlayer", {"INPUT": lyr, "TARGET_CRS": target}, name,
                    "Reproyecté '%s' a %s (%s): %%(out)s." % (lyr.name(), target.authid(), target.description()))

    @reg.tool("centroids",
              "Un punto por entidad: el centroide de cada polígono o línea. Con inside=true el punto cae siempre "
              "dentro del polígono (útil para formas en U o con huecos). Crea una capa de puntos.",
              [Param("layer", "string", "capa de polígonos o líneas"),
               Param("inside", "boolean", "punto garantizado dentro del polígono", required=False, default=False)],
              risk=RISK_EDIT, aliases={"input": "layer", "dentro": "inside"})
    def centroids(layer, inside=False):
        lyr = _vector(layer)
        if _is_points(lyr):
            raise ToolError("'%s' ya es una capa de puntos." % lyr.name())
        if inside:
            return _run("native:pointonsurface", {"INPUT": lyr}, "Puntos interiores de %s" % lyr.name(),
                        "Creé un punto dentro de cada entidad de '%s': %%(out)s." % lyr.name())
        return _run("native:centroids", {"INPUT": lyr}, "Centroides de %s" % lyr.name(),
                    "Creé los centroides de '%s': %%(out)s." % lyr.name())

    @reg.tool("count_points_in_polygons",
              "Cuenta cuántos puntos caen en cada polígono (p. ej. escuelas por municipio) y crea una copia de los "
              "polígonos con el campo del conteo.",
              [Param("points", "string", "capa de puntos"), Param("polygons", "string", "capa de polígonos"),
               Param("field", "string", "nombre del campo nuevo", required=False, default="conteo")],
              risk=RISK_EDIT, aliases={"layer": "points", "puntos": "points", "poligonos": "polygons",
                                       "zones": "polygons", "zonas": "polygons", "campo": "field"})
    def count_points_in_polygons(points, polygons, field="conteo"):
        pts, polys = _vector(points), _vector(polygons)
        if _is_polygons(pts) and _is_points(polys):
            pts, polys = polys, pts               # papeles al revés
        if not _is_points(pts) or not _is_polygons(polys):
            raise ToolError("Necesito una capa de puntos y una de polígonos (recibí '%s' y '%s')."
                            % (pts.name(), polys.name()))
        field = (field or "conteo")[:10]
        result = _run("native:countpointsinpolygon", {"POLYGONS": polys, "POINTS": pts, "FIELD": field},
                      "%s por %s" % (pts.name(), polys.name()),
                      "Conté '%s' en cada polígono de '%s': %%(out)s (campo %s)." % (pts.name(), polys.name(), field))
        out = _new_layer(result)
        if out is not None and field in out.fields().names():
            values = [f[field] for f in out.getFeatures() if f[field] is not None]
            if values:
                empty = sum(1 for v in values if v == 0)
                result["message"] += " Total: %d; máximo en un polígono: %d; polígonos sin ninguno: %d." % (
                    int(sum(values)), int(max(values)), empty)
        return result

    @reg.tool("spatial_join",
              "Unión espacial: copia a cada entidad de una capa los atributos de la entidad de otra capa donde cae "
              "o que toca (p. ej. a cada escuela, el municipio donde está). Crea una capa nueva.",
              [Param("layer", "string", "capa que recibe los atributos"),
               Param("join", "string", "capa de la que se toman los atributos"),
               Param("predicate", "string", "intersecta, dentro, contiene, toca, cruza", required=False,
                     default="intersecta"),
               Param("fields", "array", "campos a copiar (vacío = todos)", required=False)],
              risk=RISK_EDIT, aliases={"input": "layer", "join_layer": "join", "from": "join", "de": "join",
                                       "campos": "fields", "relacion": "predicate"})
    def spatial_join(layer, join, predicate="intersecta", fields=None):
        a, b = _vector(layer), _vector(join)
        code = PREDICATES.get(normalize(predicate or "intersecta").split()[0] if predicate else "intersecta")
        if code is None:
            raise ToolError("Relación desconocida '%s'. Usa intersecta, dentro, contiene, toca o cruza." % predicate)
        params = {"INPUT": a, "JOIN": b, "PREDICATE": [code], "METHOD": 1, "DISCARD_NONMATCHING": False}
        if fields:
            names = b.fields().names()
            wanted = [next((n for n in names if normalize(n) == normalize(f)), None) for f in fields]
            missing = [f for f, w in zip(fields, wanted) if w is None]
            if missing:
                raise ToolError("'%s' no tiene: %s. Campos: %s" % (b.name(), ", ".join(missing), ", ".join(names)))
            params["JOIN_FIELDS"] = wanted
        params["NON_MATCHING"] = None   # sin la capa extra de «no unidas»
        return _run("native:joinattributesbylocation", params, "%s con datos de %s" % (a.name(), b.name()),
                    "Agregué a cada entidad de '%s' los atributos de '%s' donde cae: %%(out)s." % (a.name(), b.name()))

    # ------------------------------------------------------------------ terreno (MDE)
    def _dem_scale(dem):
        return GDAL_DEGREE_SCALE if dem.crs().isGeographic() else 1.0

    def _style(result, ramp):
        out = _new_layer(result)
        if out is not None and ramp:
            try:
                reg.execute("set_raster_style", {"layer": out.id(), "ramp": ramp})
            except Exception:  # noqa: BLE001 — el estilo es cortesía, el resultado ya existe
                pass

    @reg.tool("interpolate",
              "Interpola una superficie ráster (por ejemplo un MDE) a partir de puntos o de curvas de nivel con un "
              "valor numérico (cota, lluvia…). method: 'tin' (triangulación) o 'idw' (inverso de la distancia). "
              "Las curvas de nivel se usan como líneas de estructura. pixel_size es la resolución (p. ej. 10 = "
              "10 m). break_lines: capa opcional de líneas de ruptura o de estructura extra (ríos, crestas, "
              "taludes) con su campo de cota. Crea un ráster nuevo.",
              [Param("layer", "string", "capa de puntos o de curvas de nivel"),
               Param("field", "string", "campo numérico con el valor (p. ej. cota, ELEV); vacío = usar la Z",
                     required=False),
               Param("method", "string", "tin o idw", required=False, default="tin"),
               Param("pixel_size", "number", "resolución: tamaño del píxel en unidades del mapa (metros si la "
                                             "capa está en UTM)", required=False),
               Param("break_lines", "string", "capa de líneas adicional (ruptura o estructura)", required=False),
               Param("break_field", "string", "campo de cota de break_lines (vacío = mismo campo o Z)",
                     required=False),
               Param("break_type", "string", "ruptura o estructura (para break_lines)", required=False,
                     default="ruptura"),
               Param("lines_as", "string", "cómo usar las líneas de la capa principal: estructura (curvas de "
                                           "nivel) o puntos (solo vértices)", required=False, default="estructura")],
              risk=RISK_EDIT, aliases={"input": "layer", "points": "layer", "puntos": "layer", "contours": "layer",
                                       "curvas": "layer", "campo": "field", "attribute": "field",
                                       "metodo": "method", "resolution": "pixel_size", "resolucion": "pixel_size",
                                       "cell_size": "pixel_size", "pixel": "pixel_size", "tamano_pixel": "pixel_size",
                                       "structure_lines": "break_lines", "lineas_estructura": "break_lines",
                                       "lineas_ruptura": "break_lines", "breaklines": "break_lines"})
    def interpolate(layer, field=None, method="tin", pixel_size=None, break_lines=None, break_field=None,
                    break_type="ruptura", lines_as="estructura"):
        from qgis.core import QgsWkbTypes

        def source(lyr_, fld, kind):
            """'origen::~::usarZ::~::campo::~::tipo' (tipo 0 puntos, 1 estructura, 2 ruptura)."""
            if fld:
                idx_ = lyr_.fields().indexOf(qtools._field(lyr_, fld))
                return "%s::~::0::~::%d::~::%d" % (lyr_.source(), idx_, kind)
            if QgsWkbTypes.hasZ(lyr_.wkbType()):
                return "%s::~::1::~::-1::~::%d" % (lyr_.source(), kind)
            raise ToolError("Dime el campo con la cota de '%s' (no tiene Z). Campos: %s" % (
                lyr_.name(), ", ".join(f.name() for f in lyr_.fields())))

        def _height_field(lyr_, prefer):
            """Campo de cota de una capa extra: el mismo nombre, uno típico o el único numérico."""
            names = lyr_.fields().names()
            norm = {normalize(n): n for n in names}
            for cand in ([prefer] if prefer else []) + ["cota", "elev", "elevacion", "altura", "altitud", "z",
                                                        "elevation", "height"]:
                if normalize(cand) in norm:
                    return norm[normalize(cand)]
            nums = [f.name() for f in lyr_.fields() if f.isNumeric() and normalize(f.name()) not in ("fid", "id")]
            return nums[0] if len(nums) == 1 else None

        def is_line(lyr_):
            return QgsWkbTypes.geometryType(lyr_.wkbType()) == QgsWkbTypes.GeometryType.LineGeometry \
                if hasattr(QgsWkbTypes, "GeometryType") else lyr_.geometryType() == 1

        lyr = _vector(layer)
        if field and normalize(field) not in [normalize(n) for n in lyr.fields().names()]:
            raise ToolError("'%s' no tiene el campo '%s'. Campos: %s" % (
                lyr.name(), field, ", ".join(f.name() for f in lyr.fields())))
        if not field and not QgsWkbTypes.hasZ(lyr.wkbType()):
            field = _height_field(lyr, None)
        main_kind = 0
        if is_line(lyr) and not normalize(str(lines_as or "")).startswith(("punt", "vert")):
            main_kind = 1
        parts = [source(lyr, field, main_kind)]
        ext = QgsRectangle(lyr.extent())
        extra = ""
        bl = None
        if break_lines:
            try:
                bl = _vector(break_lines)
            except ToolError:
                bl = None          # «G14D83» no es una capa: se interpola sin líneas extra
            if bl is not None and bl.id() == lyr.id():
                bl = None          # la misma capa como líneas extra no aporta nada (y duplica las curvas)
        if bl is not None:
            bf = break_field or _height_field(bl, field)
            kind = 1 if normalize(str(break_type or "")).startswith("estruct") else 2
            parts.append(source(bl, bf, kind))
            ext.combineExtentWith(bl.extent())
            extra = (" Usé '%s' como líneas de estructura." if kind == 1 else
                     " Usé '%s' como líneas de ruptura.") % bl.name()
        size = float(pixel_size or 0)
        if size <= 0:     # ~400 píxeles en el lado mayor, redondeado (19.88 → 20)
            raw = max(ext.width(), ext.height()) / 400.0 or 1.0
            mag = 10 ** math.floor(math.log10(raw))
            size = round(raw / mag) * mag
        # extensión ajustada a múltiplos del píxel, para que la resolución salga exacta (10 m = 10 m)
        ext = QgsRectangle(math.floor(ext.xMinimum() / size) * size, math.floor(ext.yMinimum() / size) * size,
                           math.ceil(ext.xMaximum() / size) * size, math.ceil(ext.yMaximum() / size) * size)
        cols = max(1, int(round(ext.width() / size)))
        rows = max(1, int(round(ext.height() / size)))
        if cols * rows > 60_000_000:
            raise ToolError("Con un píxel de %g saldrían %d x %d píxeles (demasiado). Usa un píxel más grande."
                            % (size, cols, rows))
        data = "::|::".join(parts)
        idw = normalize(str(method or "")).startswith(("idw", "inverso", "distancia"))
        if idw:
            alg, params, label = "qgis:idwinterpolation", {"INTERPOLATION_DATA": data, "DISTANCE_COEFFICIENT": 2.0,
                                                           "EXTENT": ext, "PIXEL_SIZE": size}, "IDW"
        else:
            alg, params, label = "qgis:tininterpolation", {"INTERPOLATION_DATA": data, "METHOD": 0,
                                                           "EXTENT": ext, "PIXEL_SIZE": size,
                                                           "TRIANGULATION": None}, "TIN"
        what = "curvas de nivel" if main_kind == 1 else "puntos"
        unit = "°" if lyr.crs().isGeographic() else " m"
        result = _run(alg, params, "%s %g%s de %s" % (label, size, unit, lyr.name()),
                      "Interpolé '%s' (%s, campo %s) con %s, píxel de %g (%d x %d): %%(out)s."
                      % (lyr.name(), what, field or "Z", label, size, cols, rows))
        result["message"] += extra
        _style(result, "Spectral")
        return result

    @reg.tool("triangulate",
              "Triangulación de Delaunay (red de triángulos, TIN vectorial) a partir de una capa de puntos. "
              "Crea una capa de polígonos nueva. Para una superficie ráster (MDE) usa interpolate.",
              [Param("layer", "string", "capa de puntos"),
               Param("field", "string", "campo de valores (opcional; los triángulos conservan los atributos)",
                     required=False)],
              risk=RISK_EDIT, aliases={"input": "layer", "points": "layer", "puntos": "layer", "campo": "field"})
    def triangulate(layer, field=None):
        lyr = _vector(layer)
        from qgis.core import QgsApplication
        reg_alg = QgsApplication.processingRegistry()
        alg = next((a for a in ("native:delaunaytriangulation", "qgis:delaunaytriangulation")
                    if reg_alg.algorithmById(a) is not None), "native:delaunaytriangulation")
        return _run(alg, {"INPUT": lyr}, "Triangulación de %s" % lyr.name(),
                    "Creé la triangulación de Delaunay de '%s': %%(out)s." % lyr.name())

    @reg.tool("hillshade",
              "Relieve sombreado de un MDE (sol en azimut y altitud). multidirectional=true da un sombreado "
              "más legible en zonas montañosas. Crea un ráster nuevo.",
              [Param("dem", "string", "MDE (ráster de elevación)"),
               Param("azimuth", "number", "dirección del sol en grados", required=False, default=315),
               Param("altitude", "number", "altura del sol en grados", required=False, default=45),
               Param("z_factor", "number", "exageración vertical", required=False, default=1),
               Param("multidirectional", "boolean", "sombreado multidireccional", required=False, default=False)],
              risk=RISK_EDIT, aliases={"layer": "dem", "raster": "dem", "input": "dem", "azimut": "azimuth",
                                       "altitud": "altitude", "exageracion": "z_factor", "z": "z_factor"})
    def hillshade(dem, azimuth=315, altitude=45, z_factor=1, multidirectional=False):
        lyr = _raster(dem)
        result = _run("gdal:hillshade", {"INPUT": lyr, "BAND": 1, "Z_FACTOR": float(z_factor or 1),
                                         "SCALE": _dem_scale(lyr), "AZIMUTH": float(azimuth),
                                         "ALTITUDE": float(altitude), "MULTIDIRECTIONAL": bool(multidirectional)},
                      "Sombreado de %s" % lyr.name(),
                      "Generé el relieve sombreado de '%s' (sol a %g°, %g° de altura%s): %%(out)s." % (
                          lyr.name(), float(azimuth), float(altitude),
                          ", multidireccional" if multidirectional else ""))
        return result

    @reg.tool("slope",
              "Pendiente del terreno a partir de un MDE, en grados o en porcentaje. Crea un ráster nuevo con "
              "colores de baja (amarillo) a alta (rojo).",
              [Param("dem", "string", "MDE (ráster de elevación)"),
               Param("unit", "string", "grados o porcentaje", required=False, default="grados")],
              risk=RISK_EDIT, aliases={"layer": "dem", "raster": "dem", "input": "dem", "unidad": "unit"})
    def slope(dem, unit="grados"):
        lyr = _raster(dem)
        percent = normalize(str(unit or "")).startswith(("porc", "perc", "%"))
        result = _run("gdal:slope", {"INPUT": lyr, "BAND": 1, "SCALE": _dem_scale(lyr), "AS_PERCENT": percent},
                      "Pendiente de %s" % lyr.name(),
                      "Calculé la pendiente de '%s' en %s: %%(out)s." % (lyr.name(), "porcentaje" if percent
                                                                          else "grados"))
        _style(result, "YlOrRd")
        return result

    @reg.tool("aspect",
              "Orientación de las laderas a partir de un MDE, en grados desde el norte (0-360). Crea un ráster nuevo.",
              [Param("dem", "string", "MDE (ráster de elevación)")],
              risk=RISK_EDIT, aliases={"layer": "dem", "raster": "dem", "input": "dem"})
    def aspect(dem):
        lyr = _raster(dem)
        return _run("gdal:aspect", {"INPUT": lyr, "BAND": 1, "ZERO_FLAT": True},
                    "Orientación de %s" % lyr.name(),
                    "Calculé la orientación de laderas de '%s' (grados desde el norte; 0 en zonas planas): "
                    "%%(out)s." % lyr.name())

    @reg.tool("contours",
              "Curvas de nivel a partir de un MDE, cada cierto intervalo (en las unidades de elevación del MDE, "
              "normalmente metros). Crea una capa de líneas con el campo ELEV.",
              [Param("dem", "string", "MDE (ráster de elevación)"),
               Param("interval", "number", "equidistancia entre curvas")],
              risk=RISK_EDIT, aliases={"layer": "dem", "raster": "dem", "input": "dem", "intervalo": "interval",
                                       "equidistancia": "interval", "distance": "interval", "cada": "interval"})
    def contours(dem, interval):
        lyr = _raster(dem)
        try:
            step = float(str(interval).replace(",", "."))
        except (TypeError, ValueError):
            raise ToolError("La equidistancia '%s' no es un número." % interval)
        if step <= 0:
            raise ToolError("La equidistancia debe ser mayor que cero.")
        stats = lyr.dataProvider().bandStatistics(1)
        span = stats.maximumValue - stats.minimumValue
        if span > 0 and span / step > 400:
            raise ToolError("Con %g de equidistancia saldrían unas %d curvas (el MDE va de %.0f a %.0f). Usa una "
                            "equidistancia mayor, p. ej. %g." % (step, span / step, stats.minimumValue,
                                                                  stats.maximumValue, _nice(span / 40)))
        return _run("gdal:contour", {"INPUT": lyr, "BAND": 1, "INTERVAL": step, "FIELD_NAME": "ELEV"},
                    "Curvas %g %s" % (step, lyr.name()),
                    "Generé curvas de nivel cada %g de '%s' (campo ELEV): %%(out)s." % (step, lyr.name()))

    return reg


def _nice(value):
    """Número «redondo» (1, 2, 5 × 10ⁿ) cercano a ``value``."""
    import math
    if value <= 0:
        return 1
    power = 10 ** math.floor(math.log10(value))
    for step in (1, 2, 5, 10):
        if value <= step * power:
            return step * power
    return 10 * power
