"""Climogramas y clasificación de Köppen-García con las normales del SMN.

- make_climograph: climograma de una o varias estaciones (PNG listo para un layout), con su CSV mensual y la
  explicación del clima en texto, en «SMN_Estaciones/<clave>».
- classify_climate: fórmula de Köppen modificada por García, con la explicación paso a paso (una estación) o una
  capa de puntos con el clima de cada estación (varias: por clave, seleccionadas o las que caen en un polígono).
Si faltan las normales, las baja del SMN (son archivos de 2–3 KB).
"""

import io
import math
import os

from .registry import Param, ToolError

# como en las cartas de climas de INEGI: húmedos en verdes y azules, secos en amarillos, naranjas y rojos
COLORS = {"A": "#2b8a3e", "A(C)": "#51cf66", "(A)C": "#a9e34b", "C": "#20c997", "C(E)": "#1c7ed6",
          "E": "#7048e8", "BS1": "#ffd43b", "BS0": "#ff922b", "BW": "#e03131"}


# ---------------------------------------------------------------------------------- normales
def normals_path(root, code, period=None):
    """Archivo de normales ya descargado (el periodo pedido o el más reciente que haya)."""
    from ..core import climate, smn
    folder = smn.station_folder(root, code)
    order = [period] if period else climate.PERIODS
    for per in order:
        f = os.path.join(folder, "nor%s_%s.txt" % (per, str(code).zfill(5)))
        if os.path.isfile(f):
            return f
    return None


def get_normals(root, station, period=None, cancelled=None):
    """(dict de normales, ruta). Si no están, las baja (del periodo pedido o de todos)."""
    from ..core import climate, smn
    from .source_tools import _in_thread
    code = station["CLAVE"]
    path = normals_path(root, code, period)
    if not path:
        kinds = ["normales_" + period] if period else ["normales_9120", "normales_8110", "normales_7100",
                                                      "normales_6190"]
        _in_thread(lambda: smn.download_station(station, root, kinds, cancelled=cancelled))
        path = normals_path(root, code, period)
    if not path:
        what = (" de %s" % climate.PERIOD_LABEL.get(period, period)) if period else ""
        raise ToolError("La estación %s no tiene normales climatológicas%s en el SMN." % (code, what))
    with open(path, encoding="utf-8", errors="replace") as fh:
        data = climate.parse_normals(fh.read())
    return data, path


def stations_from(qtools, root, stations=None, area=None, situacion=None, notify=None, cancelled=None):
    """Estaciones (dicts del catálogo) por clave, por polígono o por selección en la capa de estaciones."""
    from ..core import smn
    from .smn_tools import _attrs, ensure_catalog, find_stations_layer, stations_in_area
    catalog = ensure_catalog(root, notify=notify, cancelled=cancelled)
    by_code = {str(f["CLAVE"]): f for f in catalog.getFeatures()}
    if isinstance(stations, str):
        stations = smn.stations_in(stations) or [stations]
    picked, unknown = [], []
    for c in stations or []:
        v = smn.valid_station(c)
        if v and v in by_code:
            if v not in [p["CLAVE"] for p in picked]:
                picked.append(_attrs(by_code[v]))
        else:
            unknown.append(str(c))
    where = ""
    if area and not picked:
        lyr = qtools.resolve_layer(area, vector=True) if area != "seleccionadas" else find_stations_layer()
        if lyr is None:
            raise ToolError("No encuentro la capa de estaciones; pídeme «muestra las estaciones climatológicas».")
        picked = stations_in_area(lyr, catalog, situacion)
        where = lyr.name()
    return picked, unknown, where, catalog


# ---------------------------------------------------------------------------------- climograma
def draw_climograph(normals, result, path, style="gaussen", width=1800, height=1150):
    """Dibuja el climograma y lo guarda en PNG.

    gaussen: escala de precipitación = 2 × escala de temperatura (P = 2T) y se sombrean los meses secos.
    clasico: escalas independientes; también dibuja las temperaturas máxima y mínima normales."""
    from qgis.PyQt.QtCore import QPointF, QRectF, Qt
    from qgis.PyQt.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPainterPath, QPen
    from ..core import climate
    t, p = climate.series(normals)
    st = normals.get("station", {})
    img = QImage(width, height, QImage.Format.Format_ARGB32)
    img.fill(QColor("white"))
    qp = QPainter(img)
    qp.setRenderHint(QPainter.RenderHint.Antialiasing)
    L, R, top, bottom = 150, 150, 200, 210
    W, H = width - L - R, height - top - bottom
    x0, y0 = L, top + H

    def font(px, bold=False):
        f = QFont("Segoe UI")
        f.setPixelSize(px)
        f.setBold(bold)
        return f
    # títulos
    qp.setPen(QColor("#1f2937"))
    qp.setFont(font(40, True))
    qp.drawText(QRectF(0, 22, width, 52), Qt.AlignmentFlag.AlignHCenter,
                "Climograma · %s %s" % (st.get("clave", ""), st.get("nombre", "")))
    qp.setFont(font(24))
    qp.setPen(QColor("#4b5563"))
    place = ", ".join(x.title() for x in (st.get("municipio"), st.get("estado")) if x)
    coords = ""
    if st.get("lat") is not None and st.get("lon") is not None:
        coords = " · %.2f°, %.2f°" % (st["lat"], st["lon"])
    alt = (" · %d m" % st["alt"]) if st.get("alt") is not None else ""
    qp.drawText(QRectF(0, 80, width, 34), Qt.AlignmentFlag.AlignHCenter,
                "%s%s%s · Normales %s (%s)" % (place, coords, alt, normals.get("period") or "",
                                                  normals.get("credit", "SMN-CONAGUA")))
    T, P = sum(t) / 12.0, sum(p)
    qp.setFont(font(26, True))
    qp.setPen(QColor("#111827"))
    qp.drawText(QRectF(0, 122, width, 40), Qt.AlignmentFlag.AlignHCenter,
                "T media anual %.1f °C   ·   P anual %.1f mm   ·   Clima: %s" % (T, P, result["formula"]))
    # escalas
    tmax_all = max(t + [v for v in (normals.get("tmax", {}).get("normal") or []) if v is not None]) \
        if style != "gaussen" else max(t)
    tmin_all = min(t + [v for v in (normals.get("tmin", {}).get("normal") or []) if v is not None]) \
        if style != "gaussen" else min(t)
    t_lo = min(0, math.floor(tmin_all / 5.0) * 5)
    t_hi = max(10, math.ceil(tmax_all / 5.0) * 5)
    if style == "gaussen":
        t_lo = min(0, t_lo)
        t_hi = max(t_hi, math.ceil(max(p) / 2.0 / 5.0) * 5)
        p_lo, p_hi = 2 * t_lo, 2 * t_hi
    else:
        p_lo, p_hi = 0, max(20, math.ceil(max(p) / 20.0) * 20)
    ty = lambda v: y0 - (v - t_lo) / float(t_hi - t_lo) * H  # noqa: E731
    py = lambda v: y0 - (v - p_lo) / float(p_hi - p_lo) * H  # noqa: E731
    col_w = W / 12.0
    # rejilla y ejes
    qp.setFont(font(20))
    steps = 5 if (t_hi - t_lo) <= 50 else 10
    v = t_lo
    while v <= t_hi + 1e-9:
        y = ty(v)
        qp.setPen(QPen(QColor("#e5e7eb"), 1))
        qp.drawLine(QPointF(x0, y), QPointF(x0 + W, y))
        qp.setPen(QColor("#c2410c"))
        qp.drawText(QRectF(x0 - 110, y - 14, 95, 28), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    "%g" % v)
        if style == "gaussen":
            qp.setPen(QColor("#1d4ed8"))
            qp.drawText(QRectF(x0 + W + 15, y - 14, 110, 28), Qt.AlignmentFlag.AlignLeft |
                        Qt.AlignmentFlag.AlignVCenter, "%g" % (2 * v))
        v += steps
    if style != "gaussen":
        stp = 20 if p_hi <= 200 else (50 if p_hi <= 500 else 100)
        v = 0
        while v <= p_hi + 1e-9:
            qp.setPen(QColor("#1d4ed8"))
            qp.drawText(QRectF(x0 + W + 15, py(v) - 14, 110, 28), Qt.AlignmentFlag.AlignLeft |
                        Qt.AlignmentFlag.AlignVCenter, "%g" % v)
            v += stp
    qp.setPen(QPen(QColor("#374151"), 2))
    qp.drawLine(QPointF(x0, top), QPointF(x0, y0))
    qp.drawLine(QPointF(x0 + W, top), QPointF(x0 + W, y0))
    qp.drawLine(QPointF(x0, ty(0) if t_lo < 0 else y0), QPointF(x0 + W, ty(0) if t_lo < 0 else y0))
    # meses secos (Gaussen): P < 2T
    if style == "gaussen":
        for i in range(12):
            if p[i] < 2 * t[i]:
                cx = x0 + col_w * i
                qp.fillRect(QRectF(cx, ty(t[i]), col_w, py(p[i]) - ty(t[i])), QColor(251, 146, 60, 70))
    # barras de precipitación
    for i in range(12):
        cx = x0 + col_w * i + col_w * 0.17
        qp.fillRect(QRectF(cx, py(p[i]), col_w * 0.66, py(max(p_lo, 0)) - py(p[i])), QColor("#3b82f6"))
        qp.setPen(QColor("#1e3a8a"))
        qp.setFont(font(18))
        qp.drawText(QRectF(cx - 10, py(p[i]) - 28, col_w * 0.66 + 20, 24), Qt.AlignmentFlag.AlignHCenter,
                    "%.0f" % p[i])
    # temperaturas
    def line(vals, color, width_px, dash=False):
        pen = QPen(QColor(color), width_px)
        if dash:
            pen.setStyle(Qt.PenStyle.DashLine)
        qp.setPen(pen)
        path_ = QPainterPath()
        for i, val in enumerate(vals):
            pt = QPointF(x0 + col_w * (i + 0.5), ty(val))
            if i == 0:
                path_.moveTo(pt)
            else:
                path_.lineTo(pt)
        qp.setBrush(Qt.BrushStyle.NoBrush)
        qp.drawPath(path_)
    if style != "gaussen":
        for key, color in (("tmax", "#fca5a5"), ("tmin", "#fdba74")):
            vals = normals.get(key, {}).get("normal")
            if vals and all(x is not None for x in vals):
                line(vals, color, 3, dash=True)
    line(t, "#dc2626", 5)
    qp.setBrush(QBrush(QColor("#dc2626")))
    for i, val in enumerate(t):
        qp.setPen(QPen(QColor("white"), 2))
        qp.drawEllipse(QPointF(x0 + col_w * (i + 0.5), ty(val)), 8, 8)
    # meses
    qp.setPen(QColor("#111827"))
    qp.setFont(font(24, True))
    for i, m in enumerate(["E", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"]):
        qp.drawText(QRectF(x0 + col_w * i, y0 + 10, col_w, 32), Qt.AlignmentFlag.AlignHCenter, m)
    # títulos de ejes
    qp.save()
    qp.setFont(font(22, True))
    qp.setPen(QColor("#c2410c"))
    qp.translate(40, top + H / 2.0)
    qp.rotate(-90)
    qp.drawText(QRectF(-H / 2.0, -16, H, 32), Qt.AlignmentFlag.AlignHCenter, "Temperatura (°C)")
    qp.restore()
    qp.save()
    qp.setFont(font(22, True))
    qp.setPen(QColor("#1d4ed8"))
    qp.translate(width - 40, top + H / 2.0)
    qp.rotate(90)
    qp.drawText(QRectF(-H / 2.0, -16, H, 32), Qt.AlignmentFlag.AlignHCenter, "Precipitación (mm)")
    qp.restore()
    # leyenda y fuente
    ly = y0 + 62
    qp.setFont(font(21))
    items = [("bar", "#3b82f6", "Precipitación media mensual"), ("line", "#dc2626", "Temperatura media mensual")]
    if style == "gaussen":
        items.append(("box", "#fb923c", "Meses secos (P < 2T, Gaussen)"))
    else:
        items += [("dash", "#fca5a5", "Máxima"), ("dash", "#fdba74", "Mínima")]
    x = L
    for kind, color, label in items:
        if kind == "bar":
            qp.fillRect(QRectF(x, ly + 4, 34, 22), QColor(color))
        elif kind == "box":
            qp.fillRect(QRectF(x, ly + 4, 34, 22), QColor(251, 146, 60, 110))
        else:
            pen = QPen(QColor(color), 5 if kind == "line" else 3)
            if kind == "dash":
                pen.setStyle(Qt.PenStyle.DashLine)
            qp.setPen(pen)
            qp.drawLine(QPointF(x, ly + 15), QPointF(x + 34, ly + 15))
        qp.setPen(QColor("#374151"))
        qp.drawText(QRectF(x + 44, ly, 520, 30), Qt.AlignmentFlag.AlignVCenter, label)
        x += 44 + qp.fontMetrics().horizontalAdvance(label) + 50
    qp.setFont(font(19))
    qp.setPen(QColor("#6b7280"))
    qp.drawText(QRectF(L, height - 92, W, 60), Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
                "%s. Fuente: %s, normales climatológicas %s. Elaborado con Owen (QGIS)." % (
                    result["name"], normals.get("credit", "SMN-CONAGUA"), normals.get("period") or ""))
    qp.end()
    if not img.save(path):
        raise ToolError("No pude guardar el climograma en %s." % path)
    return path


def _open(path):
    try:
        from qgis.PyQt.QtCore import QUrl
        from qgis.PyQt.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
    except Exception:  # noqa: BLE001
        pass


def climate_layer(rows, root, period_label):
    """Capa de puntos (GeoPackage en SMN_Estaciones) con la fórmula de cada estación, coloreada por grupo."""
    from qgis.core import (QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem, QgsCoordinateTransformContext,
                           QgsFeature, QgsField, QgsFields, QgsGeometry, QgsMarkerSymbol, QgsPalLayerSettings,
                           QgsPointXY, QgsProject, QgsRendererCategory, QgsTextFormat, QgsVectorFileWriter,
                           QgsVectorLayer, QgsVectorLayerSimpleLabeling, QgsWkbTypes)
    from ..core import smn
    try:
        from qgis.PyQt.QtCore import QVariant
        S, D = QVariant.String, QVariant.Double
    except (ImportError, AttributeError):
        from qgis.PyQt.QtCore import QMetaType
        S, D = QMetaType.Type.QString, QMetaType.Type.Double
    fields = QgsFields()
    for name, kind in (("clave", S), ("nombre", S), ("estado", S), ("periodo", S), ("formula", S), ("grupo", S),
                       ("descripcion", S), ("t_anual", D), ("p_anual", D), ("p_t", D), ("lluv_inv", D),
                       ("oscilacion", D)):
        fields.append(QgsField(name, kind))
    path = os.path.join(root, smn.FOLDER, "climas_koppen_garcia.gpkg")
    layer_name = "climas_%s" % period_label.replace("-", "_")
    opt = QgsVectorFileWriter.SaveVectorOptions()
    opt.driverName = "GPKG"
    opt.layerName = layer_name
    opt.actionOnExistingFile = (QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer
                                if os.path.isfile(path) else QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteFile) \
        if hasattr(QgsVectorFileWriter, "ActionOnExistingFile") else \
        (QgsVectorFileWriter.CreateOrOverwriteLayer if os.path.isfile(path) else QgsVectorFileWriter.CreateOrOverwriteFile)
    try:
        point = QgsWkbTypes.Type.Point
    except AttributeError:
        point = QgsWkbTypes.Point
    w = QgsVectorFileWriter.create(path, fields, point, QgsCoordinateReferenceSystem("EPSG:4326"),
                                   QgsCoordinateTransformContext(), opt)
    for r in rows:
        f = QgsFeature(fields)
        f.setAttributes([r["clave"], r["nombre"], r["estado"], r["periodo"], r["formula"], r["grupo"],
                         r["descripcion"], r["t"], r["p"], r["pt"], r["winter"], r["osc"]])
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(r["lon"], r["lat"])))
        w.addFeature(f)
    del w
    lyr = QgsVectorLayer("%s|layername=%s" % (path, layer_name), "Climas Köppen-García (normales %s)" %
                         period_label, "ogr")
    if not lyr.isValid():
        raise ToolError("No pude abrir la capa de climas que escribí (%s)." % path)
    cats = []
    for grp in sorted({r["grupo"] for r in rows}, key=lambda g: list(COLORS).index(g) if g in COLORS else 99):
        sym = QgsMarkerSymbol.createSimple({"name": "circle", "color": COLORS.get(grp, "#868e96"), "size": "3.2",
                                            "outline_color": "white", "outline_width": "0.4"})
        cats.append(QgsRendererCategory(grp, sym, grp))
    lyr.setRenderer(QgsCategorizedSymbolRenderer("grupo", cats))
    pal = QgsPalLayerSettings()
    pal.fieldName = "formula"
    fmt = QgsTextFormat()
    fmt.setSize(7.5)
    pal.setFormat(fmt)
    pal.scaleVisibility = True
    pal.minimumScale = 1500000
    pal.maximumScale = 0
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    lyr.setLabelsEnabled(True)
    lyr.setDisplayExpression("\"clave\" || ' - ' || \"nombre\" || ': ' || \"formula\"")
    QgsProject.instance().addMapLayer(lyr)
    return lyr, path


def register(qtools):
    from . import grid_climate
    reg = qtools.registry

    def _root():
        from .source_tools import ask_download_dir
        root = ask_download_dir()
        if not root:
            raise ToolError("Falta elegir la carpeta de descargas.")
        return os.path.normpath(root)

    def _period(period):
        from ..core import climate
        if not period:
            return None
        s = str(period)
        for k, label in climate.PERIOD_LABEL.items():
            if k in s or label in s or label.split("-")[0] in s:
                return k
        raise ToolError("No conozco el periodo «%s». Hay normales 1991-2020, 1981-2010, 1971-2000 y "
                        "1961-1990." % period)

    @reg.tool("make_climograph",
              "Hace el climograma de estaciones del SMN con sus normales (las baja si faltan): barras de "
              "precipitación y línea de temperatura media; estilo «gaussen» (P = 2T, sombrea los meses secos) o "
              "«clasico» (escalas libres, con máximas y mínimas). Guarda un PNG listo para un layout, el CSV "
              "mensual y la explicación del clima de Köppen-García en la carpeta de la estación.",
              grid_climate.PARAMS + [Param("stations", "array", "claves de estación, p. ej. [\"28001\"]", required=False),
               Param("area", "string", "polígono o «seleccionadas» (estaciones seleccionadas)", required=False),
               Param("style", "string", "«gaussen» (por omisión) o «clasico»", required=False, default="gaussen"),
               Param("period", "string", "normales: 1991-2020 (por omisión, la más reciente), 1981-2010…",
                     required=False),
               Param("open", "boolean", "abrir la imagen al terminar", required=False, default=True),
               Param("excel", "boolean", "también en Excel (.xlsx) con la tabla y una gráfica editable",
                     required=False, default=False)],
              risk="read",
              aliases={"estaciones": "stations", "estacion": "stations", "claves": "stations", "clave": "stations",
                       "codes": "stations", "station": "stations", "estilo": "style", "tipo": "style",
                       "periodo": "period", "normales": "period", "abrir": "open", "poligono": "area",
                       "polygon": "area", "layer": "area", "capa": "area", "xlsx": "excel", "hoja": "excel",
                       "spreadsheet": "excel"})
    def make_climograph(stations=None, area=None, style="gaussen", period=None, open=True, excel=False,
                        point=None, source=None, rain_year=None):
        if point is not None or source or rain_year:
            if stations or period or excel:
                raise ToolError("WorldClim usa 1970–2000 y exporta los datos en CSV. Omite la estación y el periodo.")
            result = grid_climate.report(qtools, _root(), point, area, rain_year, draw_climograph, style)
            if open:
                _open(result["path"])
            return result
        from ..core import climate, smn
        from . import background
        root = _root()
        per = _period(period)
        sty = "clasico" if str(style or "").lower().startswith(("clas", "norm", "simple", "classic")) else "gaussen"
        picked, unknown, where, _cat = stations_from(qtools, root, stations, area, notify=background._notify,
                                                     cancelled=background.cancel_requested)
        if not picked:
            raise ToolError("Dime la clave de la estación (p. ej. 28001), selecciónalas en la capa de estaciones o "
                            "dime un polígono." if not unknown else
                            "No encontré en el catálogo del SMN las estaciones %s." % ", ".join(unknown))
        if len(picked) > 40:
            raise ToolError("Son %d estaciones; haz los climogramas de 40 en 40 como máximo." % len(picked))
        done, errors = [], []
        for i, st in enumerate(picked):
            background._notify(100.0 * i / len(picked), "Climograma de la estación %s…" % st["CLAVE"])
            try:
                data, npath = get_normals(root, st, per, cancelled=background.cancel_requested)
                res = climate.classify(data)
                folder = os.path.dirname(npath)
                tag = data.get("period", "").replace("-", "_")
                png = os.path.join(folder, "climograma_%s_%s.png" % (st["CLAVE"], tag))
                draw_climograph(data, res, png, sty)
                with io.open(os.path.join(folder, "normales_mensuales_%s_%s.csv" % (st["CLAVE"], tag)), "w",
                          encoding="utf-8") as fh:
                    fh.write(climate.monthly_csv(data))
                with io.open(os.path.join(folder, "clima_%s_%s.txt" % (st["CLAVE"], tag)), "w",
                          encoding="utf-8") as fh:
                    fh.write(climate.explanation_text(data["station"], res, data.get("period")).replace("**", ""))
                xlsx = None
                if excel:
                    from ..core import climate_excel
                    if climate_excel.available():
                        xlsx = climate_excel.write(data, res, os.path.join(folder, "climograma_%s_%s.xlsx" % (
                            st["CLAVE"], tag)), sty)
                done.append((st, png, res, data.get("period"), xlsx))
            except (ToolError, climate.ClimateError, smn.SmnError) as exc:
                errors.append((st["CLAVE"], str(exc)))
        if not done:
            raise ToolError("\n".join("%s: %s" % e for e in errors))
        lines = ["Hice %d climograma(s) (%s):" % (len(done), "estilo Gaussen, P = 2T" if sty == "gaussen"
                                                  else "estilo clásico"), ""]
        for st, png, res, per_label, xlsx in done:
            lines.append("- **%s** — %s: clima **%s** (normales %s)" % (st["CLAVE"], st.get("NOMBRE") or "",
                                                                        res["formula"], per_label))
            lines.append("  - Imagen: %s" % png)
            if xlsx:
                lines.append("  - Excel: %s" % xlsx)
        for code, msg in errors:
            lines.append("- ✗ **%s**: %s" % (code, msg))
        lines += ["", "Junto a cada imagen dejé el CSV con las normales mensuales y la explicación del clima. "
                      "Pídeme «explícame el clima de la estación %s» para verla aquí." % done[0][0]["CLAVE"]]
        if excel and not any(d[4] for d in done):
            lines.append("No pude hacer el Excel: a este QGIS le falta la biblioteca openpyxl (el CSV sí quedó).")
        if open and len(done) == 1:
            _open(done[0][4] or done[0][1])
        return {"message": "\n".join(lines), "files": [d[1] for d in done] + [d[4] for d in done if d[4]]}

    @reg.tool("classify_climate",
              "Clasifica el clima con el sistema de Köppen modificado por Enriqueta García a partir de las normales "
              "del SMN (las baja si faltan). Una estación: fórmula y explicación paso a paso con sus números "
              "(régimen de lluvias, límite de los secos, grupo térmico, P/T, lluvia invernal, oscilación, Ganges, "
              "canícula). Varias (por clave, seleccionadas o las que caen en un polígono): capa de puntos con el "
              "clima de cada una.",
              grid_climate.PARAMS + [Param("stations", "array", "claves de estación", required=False),
               Param("area", "string", "polígono o «seleccionadas»", required=False),
               Param("explain", "boolean", "explicar paso a paso (una estación)", required=False, default=True),
               Param("period", "string", "normales 1991-2020 (por omisión), 1981-2010…", required=False),
               Param("situacion", "string", "sólo «operando» (con área)", required=False)],
              risk="read",
              aliases={"estaciones": "stations", "estacion": "stations", "claves": "stations", "clave": "stations",
                       "codes": "stations", "station": "stations", "explicar": "explain", "periodo": "period",
                       "poligono": "area", "polygon": "area", "layer": "area", "capa": "area",
                       "status": "situacion"})
    def classify_climate(stations=None, area=None, explain=True, period=None, situacion=None,
                         point=None, source=None, rain_year=None):
        if point is not None or source or rain_year:
            if stations or period or situacion:
                raise ToolError("La malla WorldClim usa las normales 1970–2000. Omite los filtros del SMN.")
            return grid_climate.report(qtools, _root(), point, area, rain_year)
        from ..core import climate, smn
        from . import background
        root = _root()
        per = _period(period)
        picked, unknown, where, _cat = stations_from(qtools, root, stations, area, situacion,
                                                     notify=background._notify, cancelled=background.cancel_requested)
        if not picked:
            raise ToolError("Dime la clave de la estación (p. ej. 28001), selecciónalas en la capa de estaciones o "
                            "dime un polígono." if not unknown else
                            "No encontré en el catálogo del SMN las estaciones %s." % ", ".join(unknown))
        if len(picked) > 150:
            raise ToolError("Son %d estaciones; clasifícalas de 150 en 150 como máximo (o sólo las que operan)."
                            % len(picked))
        rows, errors, last = [], [], None
        for i, st in enumerate(picked):
            if background.cancel_requested():
                break
            background._notify(100.0 * i / len(picked), "Clima de la estación %s…" % st["CLAVE"])
            try:
                data, _p = get_normals(root, st, per, cancelled=background.cancel_requested)
                res = climate.classify(data)
            except (ToolError, climate.ClimateError, smn.SmnError) as exc:
                errors.append((st["CLAVE"], str(exc)))
                continue
            v = res["values"]
            last = (st, data, res)
            rows.append({"clave": st["CLAVE"], "nombre": st.get("NOMBRE") or "", "estado": st.get("ESTADO") or "",
                         "periodo": data.get("period") or "", "formula": res["formula"], "grupo":
                         ("B" + res["formula"][1:3].rstrip("(h'k")) if res["formula"].startswith("B") else res["group"],
                         "descripcion": res["name"], "t": round(v["T"], 1), "p": round(v["P"], 1),
                         "pt": round(v["pt"], 1), "winter": round(v["winter"], 1), "osc": round(v["osc"], 1),
                         "lon": st["LONGITUD"], "lat": st["LATITUD"]})
        if not rows:
            raise ToolError("\n".join("%s: %s" % e for e in errors) or "No pude clasificar ninguna estación.")
        if len(rows) == 1 and explain:
            st, data, res = last
            msg = climate.explanation_text(data["station"], res, data.get("period"))
            return {"message": msg, "formula": res["formula"], "name": res["name"]}
        period_label = rows[0]["periodo"] or "normales"
        lyr, path = climate_layer(rows, root, period_label)
        groups = {}
        for r in rows:
            groups[r["grupo"]] = groups.get(r["grupo"], 0) + 1
        lines = ["Clasifiqué %d estación(es)%s con Köppen-García (normales %s):" % (
            len(rows), (" de «%s»" % where) if where else "", period_label), ""]
        for r in rows[:25]:
            lines.append("- **%s** %s: **%s** — %s" % (r["clave"], r["nombre"], r["formula"], r["descripcion"]))
        if len(rows) > 25:
            lines.append("- … y %d más (todas en la capa)." % (len(rows) - 25))
        lines += ["", "Por grupo: %s." % ", ".join("%s %d" % (g, n) for g, n in sorted(groups.items())),
                  "Agregué la capa «%s» (en %s), coloreada por grupo y con la fórmula como etiqueta." % (lyr.name(),
                                                                                                   path)]
        for code, msg in errors:
            lines.append("✗ %s: %s" % (code, msg))
        return {"message": "\n".join(lines), "layers": [lyr.id()], "stations": [r["clave"] for r in rows]}

    @reg.tool("make_climate_maps",
              "Hace los mapas de clima de un área (polígono): interpola las normales del SMN de las estaciones "
              "del área y alrededor (temperatura corregida por altitud con un MDE del proyecto, si hay; "
              "precipitación por IDW) y clasifica cada celda con Köppen-García. Deja rasters (clima, "
              "temperatura y precipitación anuales), polígonos de climas, isotermas e isoyetas, con estilo, en un "
              "grupo del mapa, y explica el método.",
              [Param("area", "string", "capa de polígonos (sus entidades seleccionadas o todas)"),
               Param("dem", "string", "MDE para corregir la temperatura por altitud (si no, busca uno en el "
                                     "proyecto)", required=False),
               Param("cell_size", "number", "tamaño de celda en metros (si no, automático)", required=False),
               Param("period", "string", "normales 1991-2020 (por omisión), 1981-2010…", required=False)],
              risk="read",
              aliases={"poligono": "area", "polygon": "area", "layer": "area", "capa": "area", "mde": "dem",
                       "elevacion": "dem", "celda": "cell_size", "resolucion": "cell_size", "resolution": "cell_size",
                       "periodo": "period"})
    def make_climate_maps(area, dem=None, cell_size=None, period=None):
        from . import background
        root = _root()
        out = make_maps(qtools, root, area, dem, cell_size, _period(period), notify=background._notify,
                        cancelled=background.cancel_requested)
        lines = ["Hice los mapas de clima de «%s» con las normales %s de %d estaciones:" % (
            out["area_name"], out["period"], out["stations"]), ""]
        for f, km2 in out["summary"][:12]:
            lines.append("- **%s** — %s: %.0f km²" % (f, __import__("owen.core.climate_raster", fromlist=["describe"])
                                                    .describe(f), km2))
        if len(out["summary"]) > 12:
            lines.append("- … y %d climas más (ver la leyenda)." % (len(out["summary"]) - 12))
        lines.append("")
        if out["dem"]:
            if out["fixed"] == 12:
                lines.append("Temperatura corregida por altitud con «%s», con el gradiente estándar de −6.5 °C/km: "
                             "el ajuste con las estaciones no era confiable (%.1f °C/km, r² %.2f)." % (
                                 out["dem"], out["fit_gamma"], out["r2"]))
            else:
                lines.append("Temperatura corregida por altitud con «%s»: gradiente de %.1f °C/km (r² %.2f)%s." % (
                    out["dem"], out["gamma"], out["r2"],
                    "; en %d mes(es) usé el estándar de −6.5 °C/km" % out["fixed"] if out["fixed"] else ""))
        else:
            lines.append("Sin MDE en el proyecto: la temperatura no se corrigió por altitud. Agrega un MDE y "
                         "repítelo para un mapa mejor en zonas con relieve.")
        lines += ["Celdas de %.0f m (manchas pequeñas eliminadas); isotermas cada %s °C e isoyetas cada %s mm." % (out["cell"], out["t_int"],
                                                                                   out["p_int"]),
                  "Agregué el grupo «%s» (polígonos de climas, isolíneas y rasters) y dejé todo, con el método y "
                  "la leyenda, en %s." % (out["group"], out["folder"])]
        return {"message": "\n".join(lines), "layers": out["layers"], "folder": out["folder"]}


# ---------------------------------------------------------------------------------- mapas raster
MAP_CRS = "EPSG:6372"          # México ITRF2008 / LCC: distancias en metros para interpolar


def _slug(text):
    import re
    import unicodedata
    t = unicodedata.normalize("NFKD", text or "area")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^A-Za-z0-9]+", "_", t).strip("_")[:40] or "area"


def _find_dem(area_ext_6372):
    """Un MDE del proyecto que cubra el área (por nombre: mde, dem, cem, elevación, srtm, altitud…)."""
    import re
    from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject, QgsRasterLayer
    best = None
    for lyr in QgsProject.instance().mapLayers().values():
        if not isinstance(lyr, QgsRasterLayer) or lyr.bandCount() != 1:
            continue
        if not re.search(r"(?i)\b(?:mde|dem|cem|mdt|dtm|srtm|elev\w*|altitud|altura|relieve|terreno|alos|aster)\b",
                         lyr.name().replace("_", " ")):
            continue
        ext = QgsCoordinateTransform(lyr.crs(), QgsCoordinateReferenceSystem(MAP_CRS),
                                     QgsProject.instance()).transformBoundingBox(lyr.extent())
        if ext.intersects(area_ext_6372):
            cover = ext.intersect(area_ext_6372).area() / max(area_ext_6372.area(), 1)
            if best is None or cover > best[0]:
                best = (cover, lyr)
    return best[1] if best else None


def _write_tif(path, array, gt, nodata, dtype="Float32"):
    from osgeo import gdal, osr
    drv = gdal.GetDriverByName("GTiff")
    ny, nx = array.shape
    ds = drv.Create(path, nx, ny, 1, getattr(gdal, "GDT_" + dtype), options=["COMPRESS=DEFLATE", "TILED=YES"])
    ds.SetGeoTransform(gt)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(6372)
    ds.SetProjection(srs.ExportToWkt())
    band = ds.GetRasterBand(1)
    band.SetNoDataValue(nodata)
    band.WriteArray(array)
    band.FlushCache()
    ds = None
    return path


def _free_folder(folder):
    """Quita del proyecto las capas que vienen de esa carpeta (en Windows bloquean los archivos) y la deja lista;
    si algo sigue bloqueado, usa «carpeta_2», «carpeta_3»…"""
    import glob
    from qgis.core import QgsProject
    from . import background
    proj = QgsProject.instance()
    norm = os.path.normcase(os.path.abspath(folder))
    mine = [l for l in proj.mapLayers().values()
           if os.path.normcase(os.path.abspath(l.source().split("|")[0])).startswith(norm + os.sep)]
    if mine:
        background.release(mine)
    base, n = folder, 1
    while True:
        os.makedirs(folder, exist_ok=True)
        busy = False
        for f in glob.glob(os.path.join(folder, "*.tif")) + glob.glob(os.path.join(folder, "*.gpkg")):
            try:
                os.remove(f)
            except OSError:
                busy = True
                break
        if not busy:
            return folder
        n += 1
        folder = "%s_%d" % (base, n)


def _sieve(tif, min_cells):
    from osgeo import gdal
    ds = gdal.Open(tif, gdal.GA_Update)
    band = ds.GetRasterBand(1)
    mask = band.GetMaskBand()
    gdal.SieveFilter(band, mask, band, min_cells, 8)
    band.FlushCache()
    ds = None


def _contours(tif, out_gpkg, layer, interval, field):
    from osgeo import gdal, ogr, osr
    src = gdal.Open(tif)
    band = src.GetRasterBand(1)
    drv = ogr.GetDriverByName("GPKG")
    ds = drv.Open(out_gpkg, 1) if os.path.isfile(out_gpkg) else drv.CreateDataSource(out_gpkg)
    if ds.GetLayerByName(layer) is not None:
        ds.DeleteLayer(layer)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(6372)
    lyr = ds.CreateLayer(layer, srs, ogr.wkbLineString)
    lyr.CreateField(ogr.FieldDefn("id", ogr.OFTInteger))
    lyr.CreateField(ogr.FieldDefn(field, ogr.OFTReal))
    gdal.ContourGenerateEx(band, lyr, options=["LEVEL_INTERVAL=%s" % interval, "ID_FIELD=0", "ELEV_FIELD=1",
                                               "NODATA=%s" % band.GetNoDataValue()])
    ds = None
    src = None


def _polygonize(tif, out_gpkg, legend, cell_area_km2):
    from osgeo import gdal, ogr, osr
    from ..core import climate_raster as R
    src = gdal.Open(tif)
    band = src.GetRasterBand(1)
    drv = ogr.GetDriverByName("GPKG")
    ds = drv.Open(out_gpkg, 1) if os.path.isfile(out_gpkg) else drv.CreateDataSource(out_gpkg)
    if ds.GetLayerByName("climas") is not None:
        ds.DeleteLayer("climas")
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(6372)
    lyr = ds.CreateLayer("climas", srs, ogr.wkbPolygon)
    lyr.CreateField(ogr.FieldDefn("codigo", ogr.OFTInteger))
    gdal.Polygonize(band, band, lyr, 0, [], callback=None)
    for name, kind in (("formula", ogr.OFTString), ("grupo", ogr.OFTString), ("descripcion", ogr.OFTString),
                       ("area_km2", ogr.OFTReal)):
        lyr.CreateField(ogr.FieldDefn(name, kind))
    names = dict(legend)
    lyr.StartTransaction() if hasattr(lyr, "StartTransaction") else None
    for f in lyr:
        f_code = f.GetField("codigo")
        formula = names.get(f_code, "")
        f.SetField("formula", formula)
        f.SetField("grupo", R.group_of(formula))
        f.SetField("descripcion", R.describe(formula))
        f.SetField("area_km2", round(f.GetGeometryRef().GetArea() / 1e6, 2))
        lyr.SetFeature(f)
    lyr.CommitTransaction() if hasattr(lyr, "CommitTransaction") else None
    ds = None
    src = None


def _shade(hex_color, k, n):
    """Variaciones de un color base para los subtipos de un mismo grupo."""
    from qgis.PyQt.QtGui import QColor
    c = QColor(hex_color)
    if n <= 1:
        return c
    h, sat, v, _a = c.getHsv()
    t = k / max(n - 1, 1)                       # 0..1: del tono base más oscuro al más claro, girando un poco el tono
    out = QColor()
    out.setHsv((h + int(-24 + 48 * t)) % 360, max(50, int(sat * (1.0 - 0.5 * t))), min(255, int(v * (0.62 + 0.5 * t))))
    return out


def _style_layers(group_node, files, legend, period_label):
    from qgis.core import (QgsCategorizedSymbolRenderer, QgsColorRampShader, QgsFillSymbol, QgsLineSymbol,
                           QgsPalLayerSettings, QgsProject, QgsRasterLayer, QgsRasterShader,
                           QgsRendererCategory, QgsSingleBandPseudoColorRenderer, QgsSingleSymbolRenderer,
                           QgsTextBufferSettings, QgsTextFormat, QgsVectorLayer, QgsVectorLayerSimpleLabeling,
                           QgsPalettedRasterRenderer)
    from qgis.PyQt.QtGui import QColor
    from ..core import climate_raster as R
    proj = QgsProject.instance()
    added = []

    def add(lyr):
        proj.addMapLayer(lyr, False)
        group_node.addLayer(lyr)
        added.append(lyr.id())
    # colores por fórmula
    by_group = {}
    for code, f in legend:
        by_group.setdefault(R.group_of(f), []).append((code, f))
    colors = {}
    for g, items in by_group.items():
        for k, (code, f) in enumerate(items):
            colors[f] = _shade(COLORS.get(g, "#868e96"), k, len(items))

    def label(lyr, field, size=8, expr=None, line=False):
        pal = QgsPalLayerSettings()
        if line:
            from qgis.core import Qgis
            pal.placement = (Qgis.LabelPlacement.Curved if hasattr(Qgis, "LabelPlacement")
                             else QgsPalLayerSettings.Curved)
        pal.fieldName = expr or field
        pal.isExpression = bool(expr)
        fmt = QgsTextFormat()
        fmt.setSize(size)
        buf = QgsTextBufferSettings()
        buf.setEnabled(True)
        buf.setSize(0.8)
        buf.setColor(QColor("white"))
        fmt.setBuffer(buf)
        pal.setFormat(fmt)
        lyr.setLabeling(QgsVectorLayerSimpleLabeling(pal))
        lyr.setLabelsEnabled(True)
    if files.get("isoyetas"):
        iso = QgsVectorLayer("%s|layername=isoyetas" % files["isolineas"], "Isoyetas (mm)", "ogr")
        if iso.isValid():
            iso.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({"color": "29,78,216,255",
                                                                                "width": "0.35"})))
            label(iso, "p_mm", 7, "format_number(\"p_mm\", 0)", line=True)
            add(iso)
    if files.get("isotermas"):
        iso = QgsVectorLayer("%s|layername=isotermas" % files["isolineas"], "Isotermas (°C)", "ogr")
        if iso.isValid():
            iso.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({"color": "220,38,38,255",
                                                                                "width": "0.35",
                                                                                "line_style": "dash"})))
            label(iso, "t_c", 7, "format_number(\"t_c\", 0) || ' °C'", line=True)
            add(iso)
    pol = QgsVectorLayer("%s|layername=climas" % files["climas_gpkg"], "Climas Köppen-García (%s)" % period_label,
                         "ogr")
    if pol.isValid():
        cats = []
        for code, f in legend:
            sym = QgsFillSymbol.createSimple({"color": colors[f].name(), "outline_color": "255,255,255,160",
                                              "outline_width": "0.15"})
            cats.append(QgsRendererCategory(f, sym, "%s — %s" % (f, R.describe(f))))
        pol.setRenderer(QgsCategorizedSymbolRenderer("formula", cats))
        total = sum(f["area_km2"] or 0 for f in pol.getFeatures()) or 1
        label(pol, "formula", 8, "CASE WHEN \"area_km2\" >= %.2f THEN \"formula\" END" % (0.01 * total))
        add(pol)
    ras = QgsRasterLayer(files["clima_tif"], "Clima (raster) %s" % period_label)
    if ras.isValid():
        classes = [QgsPalettedRasterRenderer.Class(code, colors[f], f) for code, f in legend]
        ras.setRenderer(QgsPalettedRasterRenderer(ras.dataProvider(), 1, classes))
        add(ras)
        node = group_node.findLayer(ras.id())
        if node is not None:
            node.setItemVisibilityChecked(False)

    def pseudo(path, name, colors_, unit):
        lyr = QgsRasterLayer(path, name)
        if not lyr.isValid():
            return
        stats = lyr.dataProvider().bandStatistics(1)
        lo, hi = stats.minimumValue, stats.maximumValue
        ramp = QgsColorRampShader(lo, hi)
        ramp.setColorRampType(QgsColorRampShader.Type.Interpolated if hasattr(QgsColorRampShader, "Type")
                              else QgsColorRampShader.Interpolated)
        items = []
        for i, c in enumerate(colors_):
            v = lo + (hi - lo) * i / (len(colors_) - 1)
            items.append(QgsColorRampShader.ColorRampItem(v, QColor(c), "%.0f %s" % (v, unit)))
        ramp.setColorRampItemList(items)
        sh = QgsRasterShader()
        sh.setRasterShaderFunction(ramp)
        lyr.setRenderer(QgsSingleBandPseudoColorRenderer(lyr.dataProvider(), 1, sh))
        add(lyr)
        node = group_node.findLayer(lyr.id())
        if node is not None:
            node.setItemVisibilityChecked(False)
    pseudo(files["t_tif"], "Temperatura media anual (°C)", ["#2c7bb6", "#abd9e9", "#ffffbf", "#fdae61", "#d7191c"],
           "°C")
    pseudo(files["p_tif"], "Precipitación anual (mm)", ["#f7fbff", "#c6dbef", "#6baed6", "#2171b5", "#08306b"], "mm")
    return added


def _nice(step_range, targets=(0.5, 1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500), n=12):
    for s in targets:
        if step_range / s <= n:
            return s
    return targets[-1]


def make_maps(qtools, root, area, dem=None, cell_size=None, period=None, notify=None, cancelled=None):
    import numpy as np
    from osgeo import gdal, ogr
    from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsPointXY,
                           QgsProject, QgsRectangle)
    from ..core import climate, climate_raster as R, smn
    from .smn_tools import _attrs, ensure_catalog
    notify = notify or (lambda *_a: None)
    lyr = qtools.resolve_layer(area, vector=True)
    feats = list(lyr.selectedFeatures()) if lyr.selectedFeatureCount() else list(lyr.getFeatures())
    geoms = [QgsGeometry(f.geometry()) for f in feats if not f.geometry().isNull()]
    if not geoms or "Polygon" not in str(geoms[0].type()) and geoms[0].type() != 2:
        raise ToolError("«%s» no es de polígonos: el mapa de climas necesita un área (municipio, cuenca, estado…)."
                        % lyr.name())
    crs = QgsCoordinateReferenceSystem(MAP_CRS)
    xf = QgsCoordinateTransform(lyr.crs(), crs, QgsProject.instance())
    for g in geoms:
        g.transform(xf)
    whole = QgsGeometry.unaryUnion(geoms)
    ext = whole.boundingBox()
    span = max(ext.width(), ext.height())
    if span > 2500000:
        raise ToolError("El área es muy grande (%.0f km); haz el mapa por estado o región." % (span / 1000))
    if not cell_size:
        cell_size = max(250.0, round(span / 450.0 / 250.0) * 250.0)
    cell = float(cell_size)
    nx = int(np.ceil(ext.width() / cell)) + 1
    ny = int(np.ceil(ext.height() / cell)) + 1
    if nx * ny > 1200000:
        raise ToolError("Con celdas de %.0f m serían %d píxeles; usa celdas más grandes." % (cell, nx * ny))
    x0, ytop = ext.xMinimum() - cell / 2, ext.yMaximum() + cell / 2
    gt = (x0, cell, 0.0, ytop, 0.0, -cell)
    # estaciones alrededor (área + margen)
    notify(3, "Busco estaciones con normales alrededor del área…")
    catalog = ensure_catalog(root, notify=notify, cancelled=cancelled)
    margin = max(30000.0, 0.15 * span)
    box = QgsRectangle(ext.xMinimum() - margin, ext.yMinimum() - margin, ext.xMaximum() + margin,
                       ext.yMaximum() + margin)
    to_map = QgsCoordinateTransform(catalog.crs(), crs, QgsProject.instance())
    cand = []
    for f in catalog.getFeatures():
        pt = to_map.transform(f.geometry().asPoint())
        if box.contains(QgsPointXY(pt.x(), pt.y())):
            cand.append((f, pt))
    if len(cand) > 260:
        raise ToolError("Hay %d estaciones alrededor del área; haz el mapa de una zona más chica." % len(cand))
    stations, skipped = [], 0
    for i, (f, pt) in enumerate(cand):
        if cancelled and cancelled():
            raise ToolError("Detenido.")
        notify(5 + 45.0 * i / max(len(cand), 1), "Normales de la estación %s (%d de %d)…" % (f["CLAVE"], i + 1,
                                                                                         len(cand)))
        st = _attrs(f)
        try:
            data, _p = get_normals(root, st, period, cancelled=cancelled)
            t, p = climate.series(data)
        except (ToolError, climate.ClimateError, smn.SmnError):
            skipped += 1
            continue
        alt = st.get("ALTITUD")
        stations.append({"x": pt.x(), "y": pt.y(), "alt": float(alt) if alt is not None else None, "t": t, "p": p,
                         "clave": st["CLAVE"], "period": data.get("period")})
    if len(stations) < 5:
        raise ToolError("Sólo %d estaciones con normales alrededor del área; se necesitan al menos 5 para "
                        "interpolar." % len(stations))
    # máscara del área
    notify(52, "Preparo la cuadrícula de %d × %d celdas de %.0f m…" % (nx, ny, cell))
    mem = gdal.GetDriverByName("MEM").Create("", nx, ny, 1, gdal.GDT_Byte)
    mem.SetGeoTransform(gt)
    from osgeo import osr
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(6372)
    mem.SetProjection(srs.ExportToWkt())
    vds = ogr.GetDriverByName("Memory").CreateDataSource("m")
    vl = vds.CreateLayer("a", srs, ogr.wkbMultiPolygon)
    of = ogr.Feature(vl.GetLayerDefn())
    of.SetGeometry(ogr.CreateGeometryFromWkt(whole.asWkt()))
    vl.CreateFeature(of)
    gdal.RasterizeLayer(mem, [1], vl, burn_values=[1], options=["ALL_TOUCHED=TRUE"])
    mask = mem.GetRasterBand(1).ReadAsArray().astype(bool)
    # MDE
    dem_layer = qtools.resolve_layer(dem) if dem else _find_dem(ext)
    dem_arr = None
    if dem_layer is not None:
        notify(55, "Remuestreo el MDE «%s» a la cuadrícula…" % dem_layer.name())
        src_path = dem_layer.source()
        warped = gdal.Warp("", src_path, format="MEM", dstSRS=MAP_CRS, outputBounds=(
            x0, ytop - ny * cell, x0 + nx * cell, ytop), xRes=cell, yRes=cell, resampleAlg="average",
            dstNodata=-9999)
        if warped is not None:
            dem_arr = warped.GetRasterBand(1).ReadAsArray().astype("float64")
            dem_arr[dem_arr <= -9998] = np.nan
            valid = mask & ~np.isnan(dem_arr)
            if valid.sum() < 0.5 * mask.sum():
                dem_arr = None                     # el MDE no cubre el área
            else:
                mask = valid
                for s in stations:                 # estaciones sin altitud: la del MDE no; se dejan fuera del ajuste
                    if s["alt"] is None:
                        s["alt"] = 0.0
    # cálculo
    rows, cols = np.nonzero(mask)
    gx = x0 + (cols + 0.5) * cell
    gy = ytop - (rows + 0.5) * cell
    notify(60, "Interpolo temperatura y precipitación de los 12 meses (%d estaciones, %d celdas)…" % (
        len(stations), len(gx)))
    out = R.build(stations, gx, gy, dem_arr[rows, cols] if dem_arr is not None else None)
    notify(80, "Clasifico el clima de cada celda (Köppen-García)…")
    codes, legend = R.classify_cells(out["t"], out["p"])
    # rasters
    per_label = stations[0]["period"] or "normales"
    folder = os.path.join(root, smn.FOLDER, "mapas", "%s_%s" % (_slug(lyr.name()), per_label.replace("-", "_")))
    folder = _free_folder(folder)
    notify(88, "Escribo los rasters, los polígonos y las isolíneas…")
    clima = np.zeros((ny, nx), dtype="int16")
    clima[rows, cols] = codes
    tann = np.full((ny, nx), -9999.0, dtype="float32")
    tann[rows, cols] = out["t"].mean(axis=0)
    pann = np.full((ny, nx), -9999.0, dtype="float32")
    pann[rows, cols] = out["p"].sum(axis=0)
    files = {"clima_tif": _write_tif(os.path.join(folder, "clima_koppen_garcia.tif"), clima, gt, 0, "Int16"),
             "t_tif": _write_tif(os.path.join(folder, "temperatura_media_anual.tif"), tann, gt, -9999.0),
             "p_tif": _write_tif(os.path.join(folder, "precipitacion_anual.tif"), pann, gt, -9999.0)}
    # quita manchas más chicas que ~0.4 % del área (mín. 12 celdas), como la generalización de una carta
    min_cells = max(12, int(0.004 * len(rows)))
    _sieve(files["clima_tif"], min_cells)
    sds = gdal.Open(files["clima_tif"])
    clima = sds.GetRasterBand(1).ReadAsArray()
    sds = None
    codes = clima[rows, cols]
    files["climas_gpkg"] = os.path.join(folder, "climas_koppen_garcia.gpkg")
    counts = np.bincount(codes, minlength=max(c for c, _f in legend) + 1)
    _polygonize(files["clima_tif"], files["climas_gpkg"], [(c, f) for c, f in legend if counts[c] > 0],
                cell * cell / 1e6)
    t_rng = float(tann[rows, cols].max() - tann[rows, cols].min())
    p_rng = float(pann[rows, cols].max() - pann[rows, cols].min())
    t_int = _nice(t_rng, (1, 2, 5), 10)
    p_int = _nice(p_rng, (25, 50, 100, 200, 250, 500, 1000), 12)
    files["isolineas"] = os.path.join(folder, "isolineas.gpkg")
    _contours(files["t_tif"], files["isolineas"], "isotermas", t_int, "t_c")
    _contours(files["p_tif"], files["isolineas"], "isoyetas", p_int, "p_mm")
    files["isotermas"] = files["isoyetas"] = True
    # leyenda y método
    counts = np.bincount(codes, minlength=len(legend) + 1)
    legend = [(c, f) for c, f in legend if counts[c] > 0]
    with io.open(os.path.join(folder, "leyenda_climas.csv"), "w", encoding="utf-8") as fh:
        fh.write("codigo,formula,grupo,descripcion,celdas,area_km2\n")
        for code, f in legend:
            fh.write('%d,"%s",%s,"%s",%d,%.1f\n' % (code, f, R.group_of(f), R.describe(f), counts[code],
                                                  counts[code] * cell * cell / 1e6))
    gamma = [g * 1000 for g in out["lapse"]]
    fit_gamma = None
    if dem_arr is not None and out["fixed"]:
        fits = [R.lapse([st["alt"] for st in stations], [st["t"][m] for st in stations])[0] * 1000
                for m in out["fixed"]]
        fit_gamma = sum(fits) / len(fits)
    method = [
        "Mapa de climas de «%s» — normales %s (SMN-CONAGUA), hecho con Owen (QGIS)" % (lyr.name(), per_label), "",
        "Estaciones usadas: %d (en el área y %.0f km alrededor; %d sin normales completas se omitieron)." % (
            len(stations), margin / 1000, skipped),
        "Cuadrícula: %d × %d celdas de %.0f m en EPSG:6372 (México ITRF2008 LCC)." % (nx, ny, cell),
        ("Temperatura: corrección por altitud con el MDE «%s». Gradiente ajustado con las estaciones: %.1f °C/km en "
         "promedio (de %.1f a %.1f según el mes; r² medio %.2f). Se interpola por kernel gaussiano el residuo "
         "reducido a nivel del mar y se regresa a la altitud de cada celda." % (
             dem_layer.name(), sum(gamma) / 12, min(gamma), max(gamma), sum(out["r2"]) / 12)
         + ((" En %d mes(es) el ajuste no era confiable (menos de 8 estaciones, r² < 0.6 o fuera de −3 a −9.8 "
             "°C/km) y se usó el gradiente estándar de −6.5 °C/km." % len(out["fixed"])) if out["fixed"] else ""))
        if dem_arr is not None else
        "Temperatura: kernel gaussiano sin corrección por altitud (no había un MDE en el proyecto). En zonas con "
        "relieve conviene agregar un MDE y repetirlo.",
        "Precipitación: kernel gaussiano de las normales mensuales, sin corrección orográfica.",
        "Interpolación: regresión de kernel gaussiano (Nadaraya-Watson) con ancho de banda de %.1f km (1.2 × la "
        "distancia mediana entre estaciones vecinas): da campos suaves, sin «ojos de buey» alrededor de cada "
        "estación; no reproduce exactamente el valor de cada estación." % (out["h"] / 1000),
        "Generalización: se eliminaron manchas de clima menores a %d celdas (%.1f km²)." % (
            min_cells, min_cells * cell * cell / 1e6),
        "Clima: Köppen modificado por E. García en cada celda con sus 12 temperaturas y precipitaciones "
        "interpoladas (los mismos criterios que la explicación por estación).",
        "Isotermas cada %s °C e isoyetas cada %s mm." % (t_int, p_int), "",
        "Limitaciones: la interpolación sólo es tan buena como la red de estaciones; cerca de los bordes y en zonas "
        "sin estaciones el resultado es menos confiable. La precipitación no considera la orientación de las "
        "laderas.", "", climate.SOURCES]
    with io.open(os.path.join(folder, "metodo.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(method) + "\n")
    # capas
    root_node = QgsProject.instance().layerTreeRoot()
    gname = "Clima — %s (%s)" % (lyr.name(), per_label)
    old = root_node.findGroup(gname)
    if old is not None:
        QgsProject.instance().removeMapLayers([l.layerId() for l in old.findLayers()])
        root_node.removeChildNode(old)
    group = root_node.insertGroup(0, gname)
    added = _style_layers(group, files, legend, per_label)
    summary = [(f, counts[c] * cell * cell / 1e6) for c, f in legend]
    summary.sort(key=lambda x: -x[1])
    return {"folder": folder, "legend": legend, "summary": summary, "stations": len(stations), "skipped": skipped,
            "cell": cell, "dem": dem_layer.name() if dem_arr is not None else None,
            "gamma": sum(gamma) / 12 if dem_arr is not None else None, "r2": sum(out["r2"]) / 12,
            "fixed": len(out["fixed"]), "fit_gamma": fit_gamma,
            "t_int": t_int, "p_int": p_int, "layers": added, "period": per_label, "area_name": lyr.name(),
            "group": gname}
