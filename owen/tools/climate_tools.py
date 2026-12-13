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

COLORS = {"A": "#d9480f", "A(C)": "#f08c00", "(A)C": "#fab005", "C": "#40c057", "C(E)": "#1c7ed6",
          "E": "#5f3dc4", "BS1": "#e8b26a", "BS0": "#d4a373", "BW": "#b08968"}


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
                "%s%s%s · Normales %s (SMN-CONAGUA)" % (place, coords, alt, normals.get("period") or ""))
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
                "%s. Fuente: SMN-CONAGUA, normales climatológicas %s. Elaborado con Owen (QGIS)." % (
                    result["name"], normals.get("period") or ""))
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
        from qgis.PyQt.QtCore import QMetaType
        S, D = QMetaType.Type.QString, QMetaType.Type.Double
    except (ImportError, AttributeError):
        from qgis.PyQt.QtCore import QVariant
        S, D = QVariant.String, QVariant.Double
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
              [Param("stations", "array", "claves de estación, p. ej. [\"28001\"]", required=False),
               Param("area", "string", "polígono o «seleccionadas» (estaciones seleccionadas)", required=False),
               Param("style", "string", "«gaussen» (por omisión) o «clasico»", required=False, default="gaussen"),
               Param("period", "string", "normales: 1991-2020 (por omisión, la más reciente), 1981-2010…",
                     required=False),
               Param("open", "boolean", "abrir la imagen al terminar", required=False, default=True)],
              risk="read",
              aliases={"estaciones": "stations", "estacion": "stations", "claves": "stations", "clave": "stations",
                       "codes": "stations", "station": "stations", "estilo": "style", "tipo": "style",
                       "periodo": "period", "normales": "period", "abrir": "open", "poligono": "area",
                       "polygon": "area", "layer": "area", "capa": "area"})
    def make_climograph(stations=None, area=None, style="gaussen", period=None, open=True):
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
                done.append((st, png, res, data.get("period")))
            except (ToolError, climate.ClimateError, smn.SmnError) as exc:
                errors.append((st["CLAVE"], str(exc)))
        if not done:
            raise ToolError("\n".join("%s: %s" % e for e in errors))
        lines = ["Hice %d climograma(s) (%s):" % (len(done), "estilo Gaussen, P = 2T" if sty == "gaussen"
                                                  else "estilo clásico"), ""]
        for st, png, res, per_label in done:
            lines.append("- **%s** — %s: clima **%s** (normales %s)" % (st["CLAVE"], st.get("NOMBRE") or "",
                                                                        res["formula"], per_label))
            lines.append("  - Imagen: %s" % png)
        for code, msg in errors:
            lines.append("- ✗ **%s**: %s" % (code, msg))
        lines += ["", "Junto a cada imagen dejé el CSV con las normales mensuales y la explicación del clima. "
                      "Pídeme «explícame el clima de la estación %s» para verla aquí." % done[0][0]["CLAVE"]]
        if open and len(done) == 1:
            _open(done[0][1])
        return {"message": "\n".join(lines), "files": [d[1] for d in done]}

    @reg.tool("classify_climate",
              "Clasifica el clima con el sistema de Köppen modificado por Enriqueta García a partir de las normales "
              "del SMN (las baja si faltan). Una estación: fórmula y explicación paso a paso con sus números "
              "(régimen de lluvias, límite de los secos, grupo térmico, P/T, lluvia invernal, oscilación, Ganges, "
              "canícula). Varias (por clave, seleccionadas o las que caen en un polígono): capa de puntos con el "
              "clima de cada una.",
              [Param("stations", "array", "claves de estación", required=False),
               Param("area", "string", "polígono o «seleccionadas»", required=False),
               Param("explain", "boolean", "explicar paso a paso (una estación)", required=False, default=True),
               Param("period", "string", "normales 1991-2020 (por omisión), 1981-2010…", required=False),
               Param("situacion", "string", "sólo «operando» (con área)", required=False)],
              risk="read",
              aliases={"estaciones": "stations", "estacion": "stations", "claves": "stations", "clave": "stations",
                       "codes": "stations", "station": "stations", "explicar": "explain", "periodo": "period",
                       "poligono": "area", "polygon": "area", "layer": "area", "capa": "area",
                       "status": "situacion"})
    def classify_climate(stations=None, area=None, explain=True, period=None, situacion=None):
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
