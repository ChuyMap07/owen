"""Puntos desde una tabla (Excel, ODS o CSV) con coordenadas en cualquier sistema: grados decimales,
grados-minutos-segundos («19°01'30" N»), UTM (WGS84, ITRF2008 o NAD27) o Cónica Conforme de Lambert (INEGI)."""

import math
import os
import re

from qgis.core import (QgsCoordinateReferenceSystem, QgsFeature, QgsField, QgsGeometry, QgsPointXY, QgsProject,
                       QgsVectorLayer)

from ..core.text import normalize
from .registry import RISK_EDIT, Param, ToolError

X_HINTS = ("lon", "long", "longitud", "longitude", "lng", "x", "este", "coord_x", "x_coord", "easting", "coordx",
           "utm_x", "utmx", "e", "xutm", "x_utm", "longitud_w", "longitud_o", "lon_dd", "x_m")
Y_HINTS = ("lat", "latitud", "latitude", "y", "norte", "coord_y", "y_coord", "northing", "coordy", "utm_y", "utmy",
           "n", "yutm", "y_utm", "latitud_n", "lat_dd", "y_m")

_DMS_NUM = re.compile(r"-?\d+(?:[.,]\d+)?")


def parse_coord(value):
    """Número de un valor de celda: 19.0286, «-98,96», «19°01'30.5" N», «98 57 43 O», «N 19 1 30»."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return None if (isinstance(value, float) and math.isnan(value)) else float(value)
    text = str(value).strip()
    if not text or text.upper() in ("NULL", "NAN", "NA", "-"):
        return None
    up = text.upper()
    neg = text.startswith("-") or bool(re.search(r"[SWO]\s*$|^\s*[SWO]\b", up))
    nums = [float(n.replace(",", ".")) for n in _DMS_NUM.findall(text)]
    if not nums:
        return None
    if len(nums) == 1 and "," in text and "." not in text and re.fullmatch(r"-?\d+,\d+", text):
        nums = [float(text.replace(",", "."))]
    nums = [abs(n) for n in nums[:3]]
    val = nums[0] + (nums[1] / 60.0 if len(nums) > 1 else 0) + (nums[2] / 3600.0 if len(nums) > 2 else 0)
    return -val if neg else val


def crs_from_text(text, zone_hint=None):
    """«UTM 14N», «UTM zona 14 ITRF2008», «NAD27 UTM 13», «EPSG:32614», «6372», «geográficas», «Lambert INEGI»."""
    if not text:
        return None
    t = normalize(str(text))
    m = re.search(r"(?:epsg\s*:?\s*)?(\d{4,5})\b", t)
    if m and not re.search(r"\butm\b|\bzona\b", t):
        crs = QgsCoordinateReferenceSystem("EPSG:%s" % m.group(1))
        return crs if crs.isValid() else None
    if re.search(r"geograf|grados|lat\w* ?/? ?lon|wgs ?84$|^wgs ?84\b(?!.*utm)|4326", t) and "utm" not in t:
        return QgsCoordinateReferenceSystem("EPSG:4326")
    if re.search(r"lambert|lcc|cono|inegi|6372", t):
        return QgsCoordinateReferenceSystem("EPSG:6372")
    m = re.search(r"\butm\b\D*(\d{1,2})\s*([ns])?|zona\s*(\d{1,2})\s*([ns])?", t)
    if m or (zone_hint and "utm" in t):
        zone = int((m.group(1) or m.group(3)) if m else zone_hint)
        south = bool(m and (m.group(2) or m.group(4)) == "s")
        if re.search(r"nad ?27", t):
            code = 26700 + zone
        elif re.search(r"itrf|2008|inegi", t) and 11 <= zone <= 16 and not south:
            code = 6355 + zone             # ITRF2008 / UTM 11N–16N = EPSG:6366–6371
        else:
            code = (32700 if south else 32600) + zone
        crs = QgsCoordinateReferenceSystem("EPSG:%d" % code)
        return crs if crs.isValid() else None
    return None


def register(qtools):
    reg = qtools.registry

    def project():
        return QgsProject.instance()

    @reg.tool("add_points_from_table",
              "Crea una capa de PUNTOS desde una tabla Excel (.xlsx/.xls), LibreOffice (.ods) o CSV con columnas de "
              "coordenadas en cualquier sistema: grados decimales, grados-minutos-segundos, UTM (WGS84, ITRF2008, "
              "NAD27) o Lambert de INEGI. Detecta solo las columnas y, si puede, el sistema.",
              [Param("path", "string", "ruta del archivo"),
               Param("crs", "string", "sistema de las coordenadas si no se detecta (p. ej. 'UTM 14N', 'EPSG:6372', "
                                      "'geográficas', 'NAD27 UTM 13')", required=False),
               Param("x_field", "string", "columna de X/longitud/Este (se detecta sola)", required=False),
               Param("y_field", "string", "columna de Y/latitud/Norte (se detecta sola)", required=False),
               Param("sheet", "string", "hoja del Excel (por defecto la primera)", required=False),
               Param("name", "string", "nombre de la capa", required=False)],
              risk=RISK_EDIT, aliases={"file": "path", "archivo": "path", "excel": "path", "src": "crs",
                                       "sistema": "crs", "hoja": "sheet", "lon_field": "x_field",
                                       "lat_field": "y_field"})
    def add_points_from_table(path, crs=None, x_field=None, y_field=None, sheet=None, name=None):
        path = os.path.expanduser(str(path).strip().strip('"').strip("'"))
        if not os.path.exists(path):
            raise ToolError("No existe el archivo '%s'." % path)
        ext = os.path.splitext(path)[1].lower()
        src = path
        if sheet:
            src = "%s|layername=%s" % (path, sheet)
        if ext in (".csv", ".txt"):
            os.environ.setdefault("OGR_CSV_AUTODETECT", "")
        table = QgsVectorLayer(src, "tabla", "ogr")
        if not table.isValid():
            raise ToolError("QGIS no pudo leer '%s'%s." % (os.path.basename(path),
                                                           " (hoja %s)" % sheet if sheet else ""))
        header = table.fields().names()
        rows = [f.attributes() for f in table.getFeatures()]
        if not rows:
            raise ToolError("La tabla '%s' está vacía." % os.path.basename(path))
        # Si la primera fila trae los encabezados (el driver no los detectó), se toman de ahí.
        if all(re.fullmatch(r"Field\d+|[A-Z]", h) for h in header) and rows:
            header = [str(v) for v in rows[0]]
            rows = rows[1:]

        def pick(given, hints, avoid=None):
            if given:
                for i, h in enumerate(header):
                    if normalize(h) == normalize(given):
                        return i
                raise ToolError("La tabla no tiene la columna '%s'. Columnas: %s" % (given, ", ".join(header)))
            for hint in hints:
                for i, h in enumerate(header):
                    if i != avoid and normalize(h).replace(" ", "_") == hint:
                        return i
            for hint in hints:       # «Longitud (W)», «X UTM 14»
                if len(hint) < 3:
                    continue
                for i, h in enumerate(header):
                    if i != avoid and normalize(h).startswith(hint):
                        return i
            return None

        xi = pick(x_field, X_HINTS)
        yi = pick(y_field, Y_HINTS, avoid=xi)
        if xi is not None and xi == yi:
            raise ToolError("Elige dos columnas distintas para X e Y.")
        if xi is None or yi is None:
            raise ToolError("No encontré las columnas de coordenadas. Columnas: %s. Dime cuáles son X y Y."
                            % ", ".join(header))
        pts = []
        for r in rows:
            x, y = parse_coord(r[xi]), parse_coord(r[yi])
            pts.append((x, y))
        good = [(x, y) for x, y in pts if x is not None and y is not None]
        if not good:
            raise ToolError("Las columnas '%s' y '%s' no tienen números que pueda leer." % (header[xi], header[yi]))
        # ¿Columnas al revés? (latitud en X): en México |lon| > |lat|
        xs, ys = [p[0] for p in good], [p[1] for p in good]
        geo = all(abs(x) <= 180 for x in xs) and all(abs(y) <= 90 for y in ys)
        swapped = False
        if not geo and all(abs(x) <= 90 for x in xs) and all(abs(y) <= 180 for y in ys):
            geo, swapped = True, True
        if swapped and x_field and y_field and crs:
            swapped = False  # Respetar los ejes elegidos explícitamente, también en un SRC proyectado.
        if swapped:
            pts = [(y, x) for x, y in pts]
            xs, ys = ys, xs
        notes = []
        target = crs_from_text(crs) if crs else None
        if crs and target is None:
            raise ToolError("No reconozco el sistema «%s». Ejemplos: 'UTM 14N', 'EPSG:6372', 'geográficas'." % crs)
        if target is None:
            if geo:
                target = QgsCoordinateReferenceSystem("EPSG:4326")
                # Longitudes de México escritas sin signo («98.96» en vez de «-98.96»)
                if all(85 <= x <= 120 for x in xs) and all(13 <= y <= 34 for y in ys):
                    pts = [(-x if x is not None else None, y) for x, y in pts]
                    notes.append("Las longitudes venían sin signo y las tomé como Oeste.")
            elif all(100000 <= x <= 900000 for x in xs) and all(0 <= y <= 10000000 for y in ys):
                pc = project().crs()
                if "UTM" in pc.description().upper() or pc.authid() in ["EPSG:%d" % c for c in range(6366, 6372)]:
                    target = pc
                    notes.append("Supuse %s, el SRC del proyecto; si no es esa zona, dímelo." % pc.authid())
                else:
                    raise ToolError("Las coordenadas parecen UTM, pero no sé la zona. Dime el sistema, por ejemplo "
                                    "«UTM 14N» (WGS84), «ITRF2008 UTM 14» o «NAD27 UTM 14».")
            elif all(900000 <= x <= 4500000 for x in xs) and all(200000 <= y <= 2600000 for y in ys):
                target = QgsCoordinateReferenceSystem("EPSG:6372")
                notes.append("Parecen coordenadas Lambert de INEGI (EPSG:6372).")
            else:
                raise ToolError("No pude adivinar el sistema de coordenadas (X de %.2f a %.2f; Y de %.2f a %.2f). "
                                "Dime cuál es." % (min(xs), max(xs), min(ys), max(ys)))
        if not target.isValid():
            raise ToolError("Revisa el sistema de coordenadas antes de crear los puntos.")
        if target.isGeographic() and any(abs(x) > 180 or abs(y) > 90 for x, y in good) and not swapped:
            raise ToolError("Los valores quedan fuera del rango geográfico. Revisa X, Y y el SRC.")
        name = name or os.path.splitext(os.path.basename(path))[0]
        lyr = QgsVectorLayer("Point?crs=%s" % target.authid(), name, "memory")
        typed = _typed_fields(lyr, header, rows)
        feats, skipped = [], 0
        for r, (x, y) in zip(rows, pts):
            if x is None or y is None:
                skipped += 1
                continue
            f = QgsFeature(typed.fields())
            f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            f.setAttributes([_cast(v, typed.fields()[i]) for i, v in enumerate(r)])
            feats.append(f)
        typed.dataProvider().addFeatures(feats)
        typed.updateExtents()
        project().addMapLayer(typed)
        qtools.mark_result(typed)
        lid = typed.id()
        qtools._push_undo("capa '%s'" % name, lambda: project().removeMapLayer(lid))
        msg = "Cargué %d punto(s) de '%s' (X='%s', Y='%s') en %s (%s)." % (
            len(feats), os.path.basename(path), header[xi], header[yi], target.authid(), target.description())
        if swapped:
            notes.append("Las columnas de latitud y longitud venían al revés.")
        if skipped:
            notes.append("Se omitieron %d fila(s) sin coordenadas válidas." % skipped)
        if notes:
            msg += " " + " ".join(notes)
        return {"message": msg, "layer_id": lid}

    def _typed_fields(lyr, header, rows):
        """Recrea la capa con tipos: número si toda la columna lo es, texto si no (las claves «003» quedan texto)."""
        try:
            # En Qt5 existe QMetaType pero QgsField de QGIS 3.28 exige QVariant.
            from qgis.PyQt.QtCore import QVariant
            T_D, T_S = QVariant.Double, QVariant.String
        except (ImportError, AttributeError):
            from qgis.PyQt.QtCore import QMetaType
            T_D, T_S = QMetaType.Type.Double, QMetaType.Type.QString
        out = QgsVectorLayer("Point?crs=%s" % lyr.crs().authid(), lyr.name(), "memory")
        flds = []
        for i, h in enumerate(header):
            vals = [r[i] for r in rows if r[i] not in (None, "") and str(r[i]) != "NULL"]
            numeric = bool(vals) and all(isinstance(v, (int, float)) or
                                         re.fullmatch(r"-?\d+(?:\.\d+)?", str(v)) and not str(v).startswith("0")
                                         or str(v) == "0" for v in vals)
            flds.append(QgsField(str(h)[:60] or "campo_%d" % (i + 1), T_D if numeric else T_S))
        out.dataProvider().addAttributes(flds)
        out.updateFields()
        return out

    def _cast(v, field):
        if v is None or str(v) == "NULL":
            return None
        if field.isNumeric():
            try:
                return float(v)
            except (TypeError, ValueError):
                return None
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v)
