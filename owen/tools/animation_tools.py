"""make_time_animation: GIF o video MP4 de cómo cambia algo en el tiempo (2.55.0), con cualquier capa que tenga fechas.

Reconoce solo cuatro clases de datos (ver `core/timeline.py`): entidades con fecha, una columna por año, la misma zona
repetida cada año, y una capa o banda por fecha. Dibuja cada cuadro con los estilos de `core/map_style.py`: título, mapa,
fecha grande, contador, simbología fija para todos los cuadros, escala y línea de tiempo. No cambia capas ni proyecto.

El fondo y lo que no se mueve se dibujan una sola vez. En los mapas acumulados cada cuadro sólo dibuja lo nuevo sobre lo
anterior, así que miles de puntos tardan lo mismo que unos cuantos.
"""

import datetime as _dt
import os
import re

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsDistanceArea,
    QgsFeature,
    QgsFeatureRequest,
    QgsGraduatedSymbolRenderer,
    QgsMapRendererParallelJob,
    QgsMapSettings,
    QgsPointXY,
    QgsProject,
    QgsRasterLayer,
    QgsRectangle,
    QgsRendererRange,
    QgsSingleSymbolRenderer,
    QgsSymbol,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QEventLoop, QPointF, QRectF, QSize, Qt
from qgis.PyQt.QtGui import QColor, QFontMetricsF, QImage, QLinearGradient, QPainter, QPen, QPolygonF

from ..core import anim_export as X
from ..core import map_style as S
from ..core import norma, pastel
from ..core import timeline as T
from ..core.i18n import tr
from ..core.text import normalize
from . import background
from .normed_layout_tools import INSET_TAG, _enum, _lang
from .registry import RISK_EDIT, Param, ToolError

SIMPLE = ("singleSymbol", "categorizedSymbol", "graduatedSymbol")   # se pueden dibujar por partes sin que cambie el mapa
MAX_FRAMES = 600
_DPI = 152.0                                                        # a 1080 px, 6 pixeles por milímetro


# ---------------------------------------------------------------------------------------------------- qué hay con fecha
def _is_vector(lyr):
    return isinstance(lyr, QgsVectorLayer)


def _to_py(value):
    """QDate, QDateTime, NULL… → valor de Python que entiende `parse_when`."""
    if value is None or (hasattr(value, "isNull") and value.isNull()):
        return None
    if hasattr(value, "toPyDateTime"):
        return value.toPyDateTime() if value.isValid() else None
    if hasattr(value, "toPyDate"):
        return value.toPyDate() if value.isValid() else None
    return value


def _field_kind(field):
    name = field.typeName().lower()
    if "date" in name or "timestamp" in name:
        return "fecha"
    if field.isNumeric():
        return "entero" if "int" in name or field.precision() == 0 else "real"
    return "texto"


def _samples(lyr, fields, limit=400):
    """Muestra repartida de valores por campo (el principio de la tabla suele ser del mismo año)."""
    idx = [lyr.fields().indexOf(f) for f in fields]
    req = QgsFeatureRequest().setSubsetOfAttributes(idx)
    req.setFlags(_enum(QgsFeatureRequest, "Flag", "NoGeometry"))
    total = max(lyr.featureCount(), 0)
    step = max(1, total // limit)
    if step > 1 and total > 20000:
        req.setLimit(20000)
        step = 20000 // limit
    out = {f: [] for f in fields}
    for i, feat in enumerate(lyr.getFeatures(req)):
        if i % step:
            continue
        for f, j in zip(fields, idx):
            v = _to_py(feat.attribute(j))
            if v is not None and v != "":
                out[f].append(v)
    return out


def _time_fields(lyr):
    """[(puntaje, campo, precisión)] de los campos que dicen cuándo, del mejor al peor."""
    cands = []
    for f in lyr.fields():
        kind = _field_kind(f)
        score = 0 if kind == "real" else T.field_score(f.name(), kind)
        if score > 0:
            cands.append((score, f.name(), kind))
    if not cands:
        return []
    values = _samples(lyr, [c[1] for c in cands])
    out = []
    for score, name, _kind in cands:
        vals = values[name]
        first = T.is_dayfirst(vals)
        seen = [p for p in (T.parse_when(v, first) for v in vals) if p]
        if vals and len(seen) >= 0.7 * len(vals) and len({w for w, _p in seen}) >= 2:
            precision = min((p for _w, p in seen), key=T.UNITS.index)
            years = len({w.year for w, _p in seen})
            out.append((score + (0.5 if years > 1 else 0) + {"hora": 0.2, "dia": 0.3, "mes": 0.2}.get(precision, 0),
                        name, precision))
    return sorted(out, key=lambda r: -r[0])


def _column_series(lyr):
    names = [f.name() for f in lyr.fields() if f.isNumeric()]
    return T.group_series(names)


def _band_series(lyr):
    """Bandas con fecha en su descripción (pilas de NDVI, CHIRPS…)."""
    if not isinstance(lyr, QgsRasterLayer) or lyr.bandCount() < 2:
        return []
    names = {lyr.bandName(b): b for b in range(1, lyr.bandCount() + 1)}
    groups = T.group_series([re.sub(r"^(?:Band|Banda|Bande) \d+\s*:?\s*", "", n) for n in names])
    out = []
    for g in groups:
        items = [(w, next(b for n, b in names.items() if n.endswith(name))) for w, name in g["items"]]
        out.append(dict(g, items=items))
    return out


def _is_basemap(lyr):
    return lyr.providerType() in ("wms", "arcgismapserver", "vectortile") or not isinstance(
        lyr, (QgsVectorLayer, QgsRasterLayer))


def _candidates(layers):
    """Todo lo que se puede animar en estas capas: [{"kind", "name", "layers", "score", …}]."""
    out = []
    usable = [ly for ly in layers if ly.isValid() and not _is_basemap(ly) and not ly.customProperty(INSET_TAG)]
    for lyr in usable:
        if _is_vector(lyr):
            if lyr.geometryType() == _enum(QgsWkbTypes, "GeometryType", "NullGeometry"):
                continue
            for score, field, precision in _time_fields(lyr)[:1]:
                out.append({"kind": "fechas", "name": lyr.name(), "layers": [lyr], "field": field, "precision": precision,
                            "score": score})
            for g in _column_series(lyr)[:1]:
                out.append({"kind": "columnas", "name": lyr.name(), "layers": [lyr], "series": g, "score": 5.5})
        else:
            for g in _band_series(lyr)[:1]:
                out.append({"kind": "bandas", "name": lyr.name(), "layers": [lyr], "series": g, "score": 6})
    for g in T.group_series([ly.name() for ly in usable]):
        members = [(w, next(ly for ly in usable if ly.name() == n)) for w, n in g["items"]]
        shapes = {(type(ly).__name__, ly.geometryType() if _is_vector(ly) else 0) for _w, ly in members}
        if len(shapes) == 1:
            out.append({"kind": "capas", "name": T.without_date(members[-1][1].name()) or g["stem"], "layers": [ly for _w, ly in members],
                        "series": dict(g, items=members), "score": 6 + min(len(members), 10) / 10.0})
    return sorted(out, key=lambda c: -c["score"])


def _project_layers():
    """Capas del panel de arriba a abajo; primero las visibles."""
    nodes = [n for n in QgsProject.instance().layerTreeRoot().findLayers() if n.layer() is not None]
    return [n.layer() for n in nodes if n.isVisible()] + [n.layer() for n in nodes if not n.isVisible()]


def _matches(hint, cand):
    words = [w for w in re.findall(r"[a-z]{3,}", normalize(hint)) if w not in ("capa", "capas", "mapa", "los", "las", "del")]
    names = normalize(" ".join([cand["name"]] + [ly.name() for ly in cand["layers"]])).replace("_", " ")
    hits = sum(1 for w in words if (w[:-1] if len(w) > 4 and w.endswith("s") else w) in names)
    return hits / float(len(words)) if words else 0.0


def _choose(qtools, layer, layers, prefer):
    """La serie de tiempo que pidió la persona; si no dijo cuál, la única o la mejor del proyecto."""
    if layers:
        picked = [qtools.resolve_layer(x) for x in layers]
        if len(picked) == 1:
            return _choose(qtools, picked[0].id(), None, prefer)
        found = [c for c in _candidates(picked) if c["kind"] == "capas"]
        if not found:
            dated = [(T.date_in_name(ly.name()), ly) for ly in picked]
            if any(d is None for d, _ly in dated):
                raise ToolError("Para animar varias capas cada nombre necesita su año o su fecha, por ejemplo «NDVI 2020»: "
                                "le falta a %s." % ", ".join("'%s'" % ly.name() for d, ly in dated if d is None))
            if len({type(ly).__name__ for ly in picked}) > 1:
                raise ToolError("Esas capas son de distinto tipo: anima juntas sólo las que muestran lo mismo en otra fecha.")
            rows = sorted(((d[0], ly) for d, ly in dated), key=lambda r: r[0])
            return {"kind": "capas", "name": rows[0][1].name(), "layers": [ly for _w, ly in rows], "series": {
                "stem": "", "items": rows, "precision": min((d[1] for d, _ly in dated), key=T.UNITS.index)}}
        return found[0]
    pool = _project_layers()
    if not pool:
        raise ToolError("No hay capas en el proyecto. Carga una capa con fechas o años y te hago la animación.")
    if layer:
        quake = re.search(r"\b(?:sismos?|temblores?|quakes?|earthquakes?)\b", normalize(layer))
        owned = [ly for ly in pool if ly.customProperty("owen_ssn")] if quake else []
        one = None
        if owned and normalize(layer) in ("sismos", "sismo"):
            one = owned[0]
        else:
            try:
                one = qtools.resolve_layer(layer)
            except ToolError as exc:
                near = sorted(((_matches(layer, c), c["score"], i, c) for i, c in enumerate(_candidates(pool))),
                              key=lambda r: (-r[0], -r[1], r[2]))
                if not near:
                    raise exc
                if near[0][0] < 0.5:
                    raise ToolError("No encontré «%s» en el proyecto. Con fechas tienes: %s." % (
                        layer, ", ".join(c["name"] for _h, _s, _i, c in near[:6])))
                return near[0][3]
        found = _candidates([one])
        if prefer:
            found.sort(key=lambda c: c["kind"] != prefer)
        wide = [c for c in _candidates(pool) if c["kind"] == "capas" and one in c["layers"]]
        if found and not (wide and found[0]["score"] < 5):
            return found[0]
        if wide:
            return wide[0]
        raise ToolError("'%s' no tiene fechas que pueda reconocer. %s" % (one.name(), _NEEDS))
    found = _candidates(pool)
    if not found:
        raise ToolError("No encontré fechas en tus capas. " + _NEEDS)
    active = qtools.iface.activeLayer()
    return next((c for c in found if active is not None and active in c["layers"]), found[0])


_NEEDS = ("Para ver un cambio en el tiempo necesito una de estas cosas: un campo con fecha o año, una columna por año "
          "(POB_2010, POB_2020) o una capa por fecha (NDVI 2019, NDVI 2020).")


# ------------------------------------------------------------------------------------------------------------- dibujo
def _wait_render(layers, extent, crs, size, dpi, background_color=None, labels=True):
    """Dibuja capas en una imagen sin congelar QGIS. Sin color de fondo queda transparente."""
    ms = QgsMapSettings()
    ms.setLayers(layers)
    ms.setDestinationCrs(crs)
    ms.setExtent(extent)
    ms.setOutputSize(size)
    ms.setOutputDpi(dpi)
    ms.setTransformContext(QgsProject.instance().transformContext())
    ms.setEllipsoid(QgsProject.instance().ellipsoid())
    flag = getattr(QgsMapSettings, "Antialiasing", None)
    if flag is None:
        from qgis.core import Qgis
        flag = Qgis.MapSettingsFlag.Antialiasing
    ms.setFlag(flag, True)
    if not labels:
        draw = getattr(QgsMapSettings, "DrawLabeling", None)
        if draw is None:
            from qgis.core import Qgis
            draw = Qgis.MapSettingsFlag.DrawLabeling
        ms.setFlag(draw, False)
    ms.setBackgroundColor(QColor(background_color) if background_color else QColor(0, 0, 0, 0))
    ms.setOutputImageFormat(_enum(QImage, "Format", "Format_ARGB32_Premultiplied"))
    job = QgsMapRendererParallelJob(ms)
    loop = QEventLoop()
    job.finished.connect(loop.quit)
    job.start()
    if job.isActive():
        loop.exec() if hasattr(loop, "exec") else loop.exec_()
    job.waitForFinished()
    return job.renderedImage()


def _blank(size):
    img = QImage(size, _enum(QImage, "Format", "Format_ARGB32_Premultiplied"))
    img.fill(QColor(0, 0, 0, 0))
    return img


def _font(px, weight="Normal", kind="sans"):
    from .map_design_tools import make_font
    f = make_font(10, weight, kind)
    f.setPixelSize(max(7, int(round(px))))
    return f


def _rect(box):
    return QRectF(*[float(v) for v in box])


def _flag(*names):
    out = None
    for n in names:
        v = getattr(Qt, n, None)
        if v is None:
            v = getattr(Qt.AlignmentFlag, n)
        out = v if out is None else out | v
    return int(getattr(out, "value", out))


def _write(p, box, text, px, color, weight="Normal", kind="sans", right=False, middle=False, shrink=True):
    """Texto de un renglón que se achica hasta caber en su caja."""
    r = _rect(box)
    font = _font(px, weight, kind)
    while shrink and px > 9 and QFontMetricsF(font).horizontalAdvance(text) > r.width():
        px *= 0.95
        font = _font(px, weight, kind)
    p.setFont(font)
    p.setPen(QPen(QColor(color)))
    text = QFontMetricsF(font).elidedText(text, getattr(Qt, "ElideRight", None) or Qt.TextElideMode.ElideRight, r.width())
    p.drawText(r, _flag("AlignRight" if right else "AlignLeft", "AlignVCenter" if middle else "AlignTop"), text)
    return QFontMetricsF(font).horizontalAdvance(text)


def _no_pen(p):
    p.setPen(getattr(Qt, "NoPen", None) or Qt.PenStyle.NoPen)


def _wrap_title(text, width, px, weight, kind):
    """(renglones, tamaño): primero un renglón; si es largo, dos."""
    size = px
    while size > px * 0.72:
        if QFontMetricsF(_font(size, weight, kind)).horizontalAdvance(text) <= width:
            return [text], size
        size *= 0.96
    fm, words, best = QFontMetricsF(_font(px * 0.8, weight, kind)), text.split(), None
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        wide = max(fm.horizontalAdvance(a), fm.horizontalAdvance(b))
        if best is None or wide < best[0]:
            best = (wide, [a, b])
    return (best[1] if best else [text]), px * 0.8


# ---------------------------------------------------------------------------------------------------------- simbología
def _legend_entries(lyr, dark_halo):
    """[(tipo, dato, texto)] de una capa: tipo «symbol» (símbolo) o «color», «ramp» (colores, mínimo, máximo)."""
    if _is_vector(lyr):
        r = lyr.renderer()
        if r is None:
            return []
        items = r.legendSymbolItems()
        if r.type() == "singleSymbol":
            return [("symbol", r.symbol().clone(), lyr.name())]
        if r.type() == "heatmapRenderer":
            ramp = r.colorRamp()
            return [("ramp", [ramp.color(i / 4.0).name() for i in range(5)] if ramp else [], ("menos", "más"))]
        return [("symbol", it.symbol().clone(), it.label()) for it in items if it.symbol() is not None and it.label()]
    r = lyr.renderer()
    kind = r.type() if r is not None else ""
    if kind == "paletted":
        return [("color", c.color.name(), c.label) for c in r.classes()]
    if kind == "singlebandpseudocolor":
        fn = r.shader().rasterShaderFunction() if r.shader() else None
        items = fn.colorRampItemList() if hasattr(fn, "colorRampItemList") else []
        if len(items) > 1:
            if fn.colorRampType() == _enum(type(fn), "Type", "Interpolated"):
                return [("ramp", [(it.value, it.color.name()) for it in items], (items[0].value, items[-1].value))]
            return [("color", it.color.name(), it.label) for it in items]
    return []


class _Legend:
    """La simbología no cambia entre cuadros: se mide y se dibuja una vez."""

    def __init__(self, groups, st, u, lang, width, limit):
        self.st, self.u, self.lang = st, u, lang
        self.rows = []
        for heading, entries in groups:
            room = limit - len(self.rows)
            if room <= 1 or not entries:
                continue
            if heading and len(entries) > 1 or (entries and entries[0][0] == "ramp"):
                self.rows.append(("head", None, heading))
                room -= 1
            self.rows.extend(entries[:room])
            if len(entries) > room:
                self.rows[-1] = ("more", None, T.texts(lang)["more"] % (len(entries) - room + 1))
        fm = QFontMetricsF(_font(26 * u))
        need = max([fm.horizontalAdvance(str(t)) + 56 * u for k, _d, t in self.rows if k in ("symbol", "color", "more")] +
                   [QFontMetricsF(_font(26 * u, "DemiBold")).horizontalAdvance(str(t)) * 1.03 for k, _d, t in self.rows
                    if k == "head"] + [300 * u if any(k == "ramp" for k, _d, _t in self.rows) else 0])
        self.width = min(width, need)
        self.height = sum(self._height(k) for k, _d, _t in self.rows)

    def _height(self, kind):
        return {"head": 42, "ramp": 70, "more": 34}.get(kind, 40) * self.u

    def draw(self, p, x, y, dpi):
        u, st = self.u, self.st
        from qgis.core import QgsRenderContext
        for kind, data, text in self.rows:
            h = self._height(kind)
            if kind == "head":
                _write(p, (x, y, self.width, h), text, 26 * u, st["ink"], "DemiBold")
            elif kind == "more":
                _write(p, (x, y, self.width, h), text, 22 * u, st["muted"])
            elif kind == "ramp":
                pairs = data if data and isinstance(data[0], tuple) else [(i, c) for i, c in enumerate(data)]
                grad = QLinearGradient(QPointF(x, 0), QPointF(x + self.width, 0))
                low, high = pairs[0][0], pairs[-1][0]
                for v, c in pairs:
                    grad.setColorAt(min(max((v - low) / float((high - low) or 1), 0.0), 1.0), QColor(c))
                _no_pen(p)
                p.setBrush(grad)
                p.drawRoundedRect(QRectF(x, y + 2 * u, self.width, 16 * u), 3 * u, 3 * u)
                ends = [t if isinstance(t, str) else _short_number(t, self.lang) for t in text]
                _write(p, (x, y + 26 * u, self.width / 2, 34 * u), ends[0], 23 * u, st["muted"])
                _write(p, (x + self.width / 2, y + 26 * u, self.width / 2, 34 * u), ends[1], 23 * u, st["muted"], right=True)
            else:
                box = QRectF(x, y + 6 * u, 36 * u, 26 * u)
                if kind == "color":
                    _no_pen(p)
                    p.setBrush(QColor(data))
                    p.drawRoundedRect(box, 3 * u, 3 * u)
                else:
                    ctx = QgsRenderContext.fromQPainter(p)
                    ctx.setScaleFactor(dpi / 25.4)
                    p.save()
                    p.setClipRect(QRectF(x - 4 * u, y - 4 * u, 46 * u, h + 8 * u))
                    p.translate(box.topLeft())
                    try:
                        data.drawPreviewIcon(p, box.size().toSize(), ctx)
                    except TypeError:
                        data.drawPreviewIcon(p, box.size().toSize())
                    p.restore()
                _write(p, (x + 50 * u, y, self.width - 50 * u, h - 2 * u), str(text), 26 * u, st["ink"], middle=True)
            y += h


def _short_number(v, lang):
    if abs(v) >= 100:
        return S.number(v, lang)
    return S.number(v, lang, 0 if float(v).is_integer() else 1 if abs(v) >= 10 else 2)


# ----------------------------------------------------------------------------------------------------- estilos de datos
def _graduated(lyr, attr, breaks, colors, st, k, lang):
    """Clases con los mismos límites y colores para todos los cuadros; en puntos y líneas también crece el tamaño."""
    geom = lyr.geometryType()
    polygons = geom == _enum(QgsWkbTypes, "GeometryType", "PolygonGeometry")
    points = geom == _enum(QgsWkbTypes, "GeometryType", "PointGeometry")
    ranges = []
    n = max(len(breaks) - 1, 1)
    count = max(lyr.featureCount(), 0)
    for i in range(n):
        sym = QgsSymbol.defaultSymbol(geom)
        sym.setColor(QColor(colors[i]))
        sl = sym.symbolLayer(0)
        if polygons:
            sl.setStrokeColor(QColor(st["border"]))
            sl.setStrokeWidth((0.2 if count <= 400 else 0.08 if count <= 5000 else 0.0) * k)
        elif points:
            sym.setSize((1.8 + 4.6 * (i / float(max(n - 1, 1)))) * k)
            sl.setStrokeColor(QColor(st["halo"]))
            sl.setStrokeWidth(0.2 * k)
        else:
            sym.setWidth((0.3 + 1.1 * (i / float(max(n - 1, 1)))) * k)
        low = breaks[i] if i else breaks[0] - abs(breaks[0]) * 1e-9 - 1e-12
        high = breaks[min(i + 1, len(breaks) - 1)]
        if i == n - 1:
            high += abs(high) * 1e-9 + 1e-12
        ranges.append(QgsRendererRange(low, high, sym, S.range_label(breaks[i], breaks[min(i + 1, len(breaks) - 1)], lang)))
    r = QgsGraduatedSymbolRenderer('"%s"' % attr.replace('"', '""'), ranges)
    return r


def _class_colors(lyr, st, key, breaks):
    """Los colores que ya tenía la capa si estaba por clases; si no, los del estilo (o divergentes si hay negativos)."""
    n = max(len(breaks) - 1, 1)
    r = lyr.renderer()
    if breaks[0] < 0 < breaks[-1]:
        return pastel.interpolate(pastel.DIVERGING["pastel"], n)
    if r is not None and r.type() == "graduatedSymbol" and len(r.ranges()) > 1:
        ranges = r.ranges()
        return pastel.interpolate([g.symbol().color().name() for g in ranges], n)
    if "ramp" in st:
        return pastel.interpolate(st["ramp"], n)
    if st.get("like", key) == "oscuro":
        return pastel.interpolate(("#24454A", "#2F7F79", "#6CBF84", "#D8DD7A", "#FFF3B0"), n)
    if key == "atlas":
        return pastel.interpolate(("#F4E6BE", "#E9C27E", "#D58F55", "#B4573A", "#7A2E27"), n)
    return pastel.interpolate(pastel.RAMPS["pastel" if key == "pastel" else "morada"], n) if key in ("pastel", "academico") \
        else pastel.interpolate(("#EDF3D3", "#B6DBB4", "#72BBAF", "#3B8A9E", "#26557F"), n)


def _styled_clone(lyr, st, key, k, lang, index=0, many=True, chars=26):
    """Copia de la capa con los colores del mapa (misma idea que design_map: lo que la persona pintó se respeta)."""
    from . import map_design_tools as D
    from . import map_effects as FX
    clone = lyr.clone()
    if clone.renderer() is None:
        return clone
    if D._is_default(lyr):
        clone.setRenderer(QgsSingleSymbolRenderer(D._design_symbol(lyr, st, key, index, k, many)))
    else:
        D._tidy_classes(clone, st, lang, k, chars)
        if st.get("recolor"):
            FX.recolor(clone.renderer(), st, key, lyr.geometryType(), k, max(lyr.featureCount(), 0))
    return clone


def _raster_clone(lyr, band, colors, low, high):
    from qgis.core import QgsColorRampShader, QgsRasterShader, QgsSingleBandPseudoColorRenderer
    clone = lyr.clone()
    fn = QgsColorRampShader(low, high)
    fn.setColorRampType(_enum(QgsColorRampShader, "Type", "Interpolated"))
    n = len(colors) - 1.0
    fn.setColorRampItemList([QgsColorRampShader.ColorRampItem(low + (high - low) * i / n, QColor(c), "")
                             for i, c in enumerate(colors)])
    shader = QgsRasterShader(low, high)
    shader.setRasterShaderFunction(fn)
    r = QgsSingleBandPseudoColorRenderer(clone.dataProvider(), band, shader)
    r.setClassificationMin(low)
    r.setClassificationMax(high)
    clone.setRenderer(r)
    return clone


def _raster_range(pairs):
    lows, highs = [], []
    for lyr, band in pairs:
        dp = lyr.dataProvider()
        a, b = dp.cumulativeCut(band, 0.02, 0.98, dp.extent(), 250000)[:2]
        if b >= a:
            lows.append(a)
            highs.append(b)
    if not lows or not max(highs) > min(lows):
        return None
    return min(lows), max(highs)


# ------------------------------------------------------------------------------------------------------------- registro
def register(qtools):
    reg = qtools.registry

    @reg.tool("list_time_layers", "Dice qué capas del proyecto se pueden animar en el tiempo, de qué periodo son y con qué "
                                  "campo, columnas o capas.", [])
    def list_time_layers():
        found = _candidates(_project_layers())
        if not found:
            return {"message": "Ninguna capa tiene fechas que pueda reconocer. " + _NEEDS, "layers": []}
        lines, rows = [], []
        for c in found[:12]:
            if c["kind"] == "fechas":
                when = _read_times(c["layers"][0], c["field"], None)
                times = [w for _f, w, _e in when]
                if not times:
                    continue
                first, last, how = min(times), max(times), "campo %s" % c["field"]
            else:
                items = c["series"]["items"]
                first, last = items[0][0], items[-1][0]
                how = {"columnas": "%d columnas", "bandas": "%d bandas", "capas": "%d capas"}[c["kind"]] % len(items)
            a, b = (T.when_label(w, c.get("precision") or c["series"]["precision"], "es", True) for w in (first, last))
            lines.append("- **%s**: %s a %s (%s)" % (c["name"], a, b, how))
            rows.append({"name": c["name"], "kind": c["kind"], "start": a, "end": b})
        return {"message": "Esto se puede animar:\n%s\nPide por ejemplo «haz un GIF de %s»." % ("\n".join(lines),
                                                                                             rows[0]["name"]), "layers": rows}

    @reg.tool("make_time_animation",
              "GIF o video MP4 de cómo cambia algo en el tiempo, con cualquier capa que tenga fechas o años: entidades con "
              "fecha, una columna por año (POB_2010, POB_2020), zonas repetidas cada año con un valor, o una capa por "
              "fecha (NDVI 2019, NDVI 2020). Reconoce sola el campo y el paso. No cambia las capas.",
              [Param("layer", "string", "capa con fechas (si no, la que encuentre)", required=False),
               Param("layers", "array", "varias capas, una por fecha", required=False),
               Param("time_field", "string", "campo de fecha o año", required=False),
               Param("end_field", "string", "campo con la fecha de término", required=False),
               Param("value", "string", "campo o variable que se pinta por clases", required=False),
               Param("step", "string", "paso: hora, dia, semana, mes, trimestre, año, «5 años»…", required=False),
               Param("start", "string", "desde (AAAA o AAAA-MM-DD)", required=False),
               Param("end", "string", "hasta", required=False),
               Param("mode", "string", "acumulado (lo anterior se queda) | periodo (sólo lo de cada cuadro)", required=False),
               Param("format", "string", "gif | mp4 | ambos", required=False, default="gif"),
               Param("size", "string", "presentacion (16:9) | cuadrado (redes) | historia (vertical)", required=False,
                     default="presentacion"),
               Param("style", "string", "claro | oscuro | atlas | pastel | brillo | academico", required=False,
                     default="claro"),
               Param("title", "string", "título", required=False),
               Param("subtitle", "string", "subtítulo", required=False),
               Param("seconds", "number", "duración total en segundos", required=False),
               Param("speed", "number", "0.5 = la mitad de rápido, 2 = el doble", required=False),
               Param("extent", "string", "datos | vista (lo que se ve ahora)", required=False, default="datos"),
               Param("source", "string", "fuente de los datos", required=False),
               Param("path", "string", "archivo de salida", required=False)],
              risk=RISK_EDIT,
              aliases={"capa": "layer", "capas": "layers", "campo": "time_field", "campo_fecha": "time_field",
                       "date_field": "time_field", "field": "time_field", "valor": "value", "variable": "value",
                       "value_field": "value", "paso": "step", "interval": "step", "desde": "start", "hasta": "end",
                       "modo": "mode", "formato": "format", "tamano": "size", "estilo": "style", "titulo": "title",
                       "duracion": "seconds", "duration": "seconds", "fuente": "source", "output": "path"})
    def make_time_animation(layer=None, layers=None, time_field=None, end_field=None, value=None, step=None, start=None,
                            end=None, mode=None, format="gif", size="presentacion", style="claro", title=None,
                            subtitle=None, seconds=None, speed=None, extent="datos", source=None, path=None):
        asked = {k: v for k, v in (
            ("layer", layer), ("layers", layers), ("time_field", time_field), ("end_field", end_field), ("value", value),
            ("step", step), ("start", start), ("end", end), ("mode", mode), ("format", format), ("size", size), ("style", style),
            ("title", title), ("subtitle", subtitle), ("seconds", seconds), ("speed", speed), ("extent", extent),
            ("source", source)) if v not in (None, "", [])}
        job = _Animation(qtools, style, size, format, path)
        try:
            job.load(_pick(qtools, layer, layers, time_field, value), time_field, end_field, value, step, start, end, mode)
            job.texts(title, subtitle, source)
            job.place(extent)
            done = job.run(seconds, speed)
            T.LAST.clear()
            T.LAST.update(asked)
            if not layer and not layers:                     # la eligió Owen: al repetir debe ser la misma
                T.LAST["layer" if job.kind != "capas" else "layers"] = job.members[0].id() if job.kind != "capas" else \
                    [ly.id() for ly in job.members]
            return done
        finally:
            job.clean()

    return reg


def _pick(qtools, layer, layers, time_field, value):
    if layer and time_field and not layers:                  # dijo capa y campo: no hay nada que adivinar
        lyr = qtools.resolve_layer(layer, vector=True)
        name = _field_name(lyr, time_field)
        return {"kind": "fechas", "name": lyr.name(), "layers": [lyr], "field": name, "precision": None}
    prefer = None
    if value and layer:
        # «evolución de POB»: la palabra puede ser el nombre común de las columnas por año
        try:
            lyr = qtools.resolve_layer(layer, vector=True)
            if any(_stem_matches(value, g["stem"]) for g in _column_series(lyr)):
                prefer = "columnas"
        except ToolError:
            pass
    return _choose(qtools, layer, layers, prefer)


def _stem_matches(want, stem):
    a, b = normalize(want).replace("_", " ").strip(), normalize(stem).replace("_", " ").strip()
    found = T.date_in_name(want)
    if found:
        a = found[2]
    return bool(a) and (a == b or (len(b) >= 3 and (a.startswith(b) or b.startswith(a))))


def _field_name(lyr, name):
    names = [f.name() for f in lyr.fields()]
    if name in names:
        return name
    same = [f for f in names if normalize(f) == normalize(name)]
    if same:
        return same[0]
    raise ToolError("'%s' no tiene el campo «%s». Tiene: %s." % (lyr.name(), name, ", ".join(names[:25])))


def _read_times(lyr, field, end_field):
    """[(id, inicio, fin o None)] de las entidades con fecha legible."""
    idx = [lyr.fields().indexOf(f) for f in (field, end_field) if f]
    first = T.is_dayfirst(_samples(lyr, [field])[field]) if _field_kind(lyr.fields().at(idx[0])) == "texto" else True
    req = QgsFeatureRequest().setSubsetOfAttributes(idx)
    req.setFlags(_enum(QgsFeatureRequest, "Flag", "NoGeometry"))
    out = []
    for f in lyr.getFeatures(req):
        a = T.parse_when(_to_py(f.attribute(idx[0])), first)
        if not a:
            continue
        b = T.parse_when(_to_py(f.attribute(idx[1])), first) if len(idx) > 1 else None
        out.append((f.id(), a[0], b[0] if b and b[0] >= a[0] else None))
    return out


def _limit(text, last=False):
    """«2015», «marzo de 2015», «2015-03-01» → instante; con `last`, el final de ese periodo."""
    if text in (None, ""):
        return None
    found = T.parse_when(text)
    if not found:
        raise ToolError("No entendí la fecha «%s»: escribe por ejemplo 2015 o 2015-03-01." % text)
    when, precision = found
    if not last:
        return when
    return T.add(when, precision if precision != "hora" else "hora", 1) - _dt.timedelta(seconds=1)


class _Animation:
    def __init__(self, qtools, style, size, fmt, path):
        self.qtools, self.lang = qtools, _lang()
        self.key, drawn = S.flat_style(style)
        self.st = S.STYLES[self.key]
        self.dark = self.st.get("like", self.key) == "oscuro"
        f = normalize(str(fmt or "gif"))
        both = re.search(r"\b(?:ambos|los dos|both|todos)\b", f) or ("gif" in f and re.search(r"mp4|video", f))
        self.formats = ["gif", "mp4"] if both else ["mp4"] if re.search(r"mp4|video|avi|mov|webm|h264", f) else ["gif"]
        self.asked, self.notes = path, [tr(S.FLAT_NOTE)] if drawn else []
        if path and not both and str(path).lower().endswith((".gif", ".mp4")):
            self.formats = [str(path).lower()[-3:]]
        self.size_name = T.parse_size(size)
        w, h = T.SIZES[self.size_name]
        if self.formats == ["gif"]:                          # un GIF a tamaño completo pesa demasiado para compartirlo
            w, h = (960, 540) if w > h else (720, 720) if w == h else (540, 960)
        self.w, self.h = w, h
        self.dpi = _DPI * min(w, h) / 1080.0
        self.k = 1.35                                        # se ve en un teléfono: símbolos más grandes que en papel
        self.private = []
        self.counts = None
        self.value_name = ""
        self.interval = False
        self.batch = None
        self.temp_layers = []

    # ------------------------------------------------------------------ datos
    def load(self, cand, time_field, end_field, value, step, start, end, mode):
        self.cand, self.kind = cand, cand["kind"]
        self.members = cand["layers"]
        lo, hi = _limit(start), _limit(end, True)
        if lo and hi and lo > hi:
            lo, hi = _limit(end), _limit(start, True)
        if self.kind == "fechas":
            self._load_dates(cand, time_field, end_field, value, step, lo, hi, mode)
        else:
            self._load_series(cand, value, lo, hi)
            if step:
                self.notes.append("Usé las fechas que tienen los datos: el paso no se puede cambiar cuando hay un valor "
                                  "por fecha.")

    def _load_dates(self, cand, time_field, end_field, value, step, lo, hi, mode):
        lyr = cand["layers"][0]
        field = _field_name(lyr, time_field) if time_field else cand["field"]
        names = [f.name() for f in lyr.fields()]
        stop = _field_name(lyr, end_field) if end_field else None
        if stop is None:
            partner = T.end_partner(field, names)
            if partner and _field_kind(lyr.fields().at(lyr.fields().indexOf(partner))) in ("fecha", "texto", "entero"):
                stop = partner
        rows = _read_times(lyr, field, stop)
        if not rows:
            raise ToolError("El campo «%s» de '%s' no tiene fechas que pueda leer." % (field, lyr.name()))
        total = max(lyr.featureCount(), 0)
        if total > len(rows):
            self.notes.append("%s de %s entidades no tienen fecha y no aparecen." % (S.number(total - len(rows)),
                                                                                     S.number(total)))
        if stop and not any(b for _i, _a, b in rows):
            stop = None
        if lo or hi:
            rows = [r for r in rows if (lo is None or (r[2] or r[1]) >= lo) and (hi is None or r[1] <= hi)]
            if not rows:
                raise ToolError("No hay datos de '%s' en ese periodo." % lyr.name())
        first = max(min(r[1] for r in rows), lo) if lo else min(r[1] for r in rows)
        last = max(max(r[1] for r in rows), max((r[2] for r in rows if r[2]), default=first))
        last = min(last, hi) if hi else last
        precision = cand.get("precision")
        if not precision:
            precision = min((T.parse_when(v)[1] for v in _samples(lyr, [field])[field] if T.parse_when(v)),
                            key=T.UNITS.index, default="dia")
        self.step = T.parse_step(step) if step else T.auto_step(first, last, precision)
        if self.step is None:
            raise ToolError("No entendí el paso «%s»: usa hora, día, semana, mes, trimestre, año o «5 años»." % step)
        if T.UNITS.index(self.step[0]) < T.UNITS.index(precision):
            self.notes.append("Los datos sólo dicen el %s, así que cada cuadro es un %s." % ((T.step_text((precision, 1)),) * 2))
            self.step = (precision, 1)
        if T.count_frames(first, last, self.step) > MAX_FRAMES:
            wanted, self.step = self.step, T.auto_step(first, last, precision, 300)
            self.notes.append("Con un cuadro por %s saldrían demasiados; usé %s." % (T.step_text(wanted),
                                                                                     T.step_text(self.step)))
        self.frames = T.frames(first, last, self.step)
        starts = [a for a, _b in self.frames]
        self.labels = [T.label(a, b, self.step, self.lang) for a, b in self.frames]
        self.ticks = [T.label(a, b, self.step, self.lang, True) for a, b in self.frames]
        self.lyr = lyr
        self.value = self._panel_value(lyr, value, [r[1] for r in rows], names, (field, stop))
        m = normalize(str(mode or ""))
        if re.search(r"period|solo|only|ventana|window|cada|each", m):
            self.mode = "periodo"
        elif re.search(r"acum|cumul|suma", m):
            self.mode = "acumulado"
        else:
            self.mode = "periodo" if self.value or stop else "acumulado"
        if self.value and self.repeated and self.mode == "acumulado":
            self.mode = "periodo"
            self.notes.append("Cada lugar se repite en cada fecha, así que cada cuadro muestra sólo la suya.")
        n = len(self.frames)
        self.interval = bool(stop)
        self.enter = [[] for _ in range(n)]
        self.leave = [[] for _ in range(n + 1)]
        for fid, a, b in rows:
            i = max(T.frame_index(a, starts), 0)
            if i >= n:
                continue
            self.enter[i].append(fid)
            out = n if self.mode == "acumulado" else i + 1
            if stop:                                         # sin fecha de término sigue activo hasta el final
                out = min(T.frame_index(b, starts) + 1, n) if b else n
            self.leave[max(out, i + 1)].append(fid)
        self.counts = [len(e) for e in self.enter]
        self.shown_ids = {fid for e in self.enter for fid in e}

    def _panel_value(self, lyr, value, times, names, used):
        """Campo que se pinta por clases, y si la capa repite cada lugar en cada fecha."""
        self.repeated = False
        polygons = lyr.geometryType() == _enum(QgsWkbTypes, "GeometryType", "PolygonGeometry")
        distinct = len(set(times))
        if polygons and distinct > 1:
            from .map_design_tools import _name_field
            key = next((f for f in names if normalize(f) in ("cvegeo", "cve_geo", "clave", "id", "codigo", "code", "iso",
                                                            "iso_a3", "cve_mun", "cve_ent")), None)
            for f in [x for x in (key, _name_field(lyr)) if x]:
                places = lyr.uniqueValues(lyr.fields().indexOf(f))
                if len(places) < 0.6 * len(times):
                    self.repeated = True
                    break
        if value:
            exact = _field_name(lyr, value)
            if not lyr.fields().at(lyr.fields().indexOf(exact)).isNumeric():
                raise ToolError("«%s» no es numérico: para pintar por clases necesito un número." % exact)
            return exact
        if not self.repeated:
            return None
        r = lyr.renderer()
        if r is not None and r.type() == "graduatedSymbol" and r.classAttribute() in names:
            return r.classAttribute()
        nums = [f.name() for f in lyr.fields() if f.isNumeric() and f.name() not in used and not re.match(
            r"(?:fid|id|objectid|gid|cve\w*|clave|shape\w*|area\w*|perim\w*|lat\w*|lon\w*|ano|anio|year|mes|month|dia)$",
            normalize(f.name()).replace(" ", "_"))]
        if len(nums) == 1:
            return nums[0]
        if not nums:
            return None
        raise ToolError("'%s' repite cada lugar en cada fecha. ¿Qué dato pinto? Tiene: %s." % (lyr.name(),
                                                                                              ", ".join(nums[:12])))

    def _load_series(self, cand, value, lo, hi):
        series = cand["series"]
        if self.kind == "columnas" and value:
            options = _column_series(cand["layers"][0])
            hit = [g for g in options if _stem_matches(value, g["stem"])]
            if hit:
                series = hit[0]
            elif len(options) > 1 or normalize(value) not in normalize(series["stem"]):
                raise ToolError("'%s' no tiene columnas por año de «%s». Tiene: %s." % (
                    cand["layers"][0].name(), value, ", ".join("%s (%d)" % (g["stem"] or "años", len(g["items"]))
                                                               for g in options)))
        items = [(w, x) for w, x in series["items"] if (lo is None or w >= lo or
                                                       T.when_label(w, series["precision"]) == T.when_label(lo, series["precision"]))
                 and (hi is None or w <= hi)]
        if len(items) < 2:
            raise ToolError("En ese periodo hay menos de dos fechas: no hay cambio que mostrar.")
        self.items = items
        self.frames = [(w, w) for w, _x in items]
        p = series["precision"]
        self.labels = [T.when_label(w, p, self.lang) for w, _x in items]
        self.ticks = [T.when_label(w, p, self.lang, True) for w, _x in items]
        self.mode, self.value = "periodo", value
        if self.kind == "columnas":
            self.lyr = cand["layers"][0]
            alias = self.lyr.attributeAlias(self.lyr.fields().indexOf(items[-1][1]))
            clean = T.date_in_name(alias) if alias else None
            self.value_name = (clean[2] if clean else series["stem"]) or series["stem"]
            self.value_name = re.sub(r"\b(?:de|en|del|of|in)$", "", self.value_name).strip()
            self.value_name = T.variable_name(self.value_name)
        else:
            self.lyr = items[0][1] if self.kind == "capas" else cand["layers"][0]

    # ------------------------------------------------------------------ textos
    def texts(self, title, subtitle, source):
        from ..core import map_review as R
        span = T.span_label(self.frames[0][0], self.frames[-1][1] + _dt.timedelta(seconds=self.kind != "fechas"), self.lang, self.labels[-1])
        name = self.cand["name"] if self.kind == "capas" else self.lyr.name()
        title = (title or "").strip()
        if not title:
            title = R.pretty_name(name) if hasattr(R, "pretty_name") else name
            title = title[:1].upper() + title[1:]
            if self.value_name and normalize(self.value_name) not in normalize(title):
                title = "%s: %s" % (title, self.value_name if self.value_name.isupper() else
                                    self.value_name[:1].lower() + self.value_name[1:])
            if not re.search(r"\b(?:1[5-9]|20)\d{2}\b", title):
                title = "%s, %s" % (title, span)
        self.title, self.subtitle = title, (subtitle or "").strip()
        try:
            from ..core import settings
            folder = settings.download_dir()
        except Exception:  # noqa: BLE001
            folder = None
        infos = [{"name": ly.name(), "source": ly.source(), "provider": ly.providerType()}
                 for ly in self.members + [x for x in self._others() if _is_basemap(x)]]
        found = [source.strip()] if source and source.strip() else R.guess_sources(infos, folder)
        self.known_source = bool(found)
        self.source = T.texts(self.lang)["source"] % "; ".join(found) if found else ""

    def _others(self):
        """Capas visibles que acompañan (no son parte de la serie)."""
        nodes = QgsProject.instance().layerTreeRoot().findLayers()
        moving = {ly.id() for ly in self.members}
        return [n.layer() for n in nodes if n.isVisible() and n.layer() is not None and n.layer().isValid() and
                n.layer().id() not in moving and not n.layer().customProperty(INSET_TAG)]

    # ------------------------------------------------------------------ área, proyección y cajas
    def place(self, extent):
        project = QgsProject.instance()
        pcrs = project.crs()
        if not pcrs.isValid():
            pcrs = self.lyr.crs()
        if normalize(str(extent or "")) in ("vista", "view", "actual", "vista actual", "current view", "lienzo"):
            area = QgsRectangle(self.qtools.active_canvas().extent())
        else:
            area = QgsRectangle()
            area.setNull() if hasattr(area, "setNull") else None
            boxes = []
            for ly in ([x for _w, x in self.items] if self.kind == "capas" else [self.lyr]):
                box = self._shown_box(ly) if self.kind == "fechas" else ly.extent()
                if not box.isEmpty() or (box.isFinite() and box.width() + box.height() > 0):
                    boxes.append(QgsCoordinateTransform(ly.crs(), pcrs, project).transformBoundingBox(box))
            if boxes:
                area = QgsRectangle(boxes[0])
                for b in boxes[1:]:
                    area.combineExtentWith(b)
        if not area.isFinite() or area.width() + area.height() <= 0:
            if self.kind == "fechas" and area.isFinite():
                area = QgsRectangle(area.xMinimum(), area.yMinimum(), area.xMaximum(), area.yMaximum())
                area.grow(0.05 if pcrs.isGeographic() else 5000)
            else:
                raise ToolError("La capa está vacía o no sé dónde está: revisa su SRC.")
        if area.width() <= 0 or area.height() <= 0:
            area.grow(max(area.width(), area.height()) * 0.2)
        wgs = QgsCoordinateReferenceSystem("EPSG:4326")
        to_wgs = QgsCoordinateTransform(pcrs, wgs, project)
        center = to_wgs.transform(area.center())
        self.crs = pcrs
        if pcrs.isGeographic() or pcrs.authid() in ("EPSG:3857", "EPSG:900913"):
            box = to_wgs.transformBoundingBox(area)
            if any(_is_basemap(ly) for ly in self._others()) and not pcrs.isGeographic():
                pass                                         # las teselas se ven nítidas en su propia proyección
            elif box.width() <= 9 and abs(center.y()) < 80:
                self.crs = QgsCoordinateReferenceSystem("EPSG:%d" % norma.utm_zone(center.x(), center.y())[2])
            elif box.width() < 100:
                self.crs = QgsCoordinateReferenceSystem.fromProj(
                    "+proj=laea +lat_0=%.2f +lon_0=%.2f +datum=WGS84 +units=m +no_defs" % (center.y(), center.x()))
        area = QgsCoordinateTransform(pcrs, self.crs, project).transformBoundingBox(area)
        serif = self.st["title"]
        self.title_weight = "Bold" if serif == "sans" else "DemiBold"
        u = min(self.w, self.h) / 1080.0
        self.title_lines, self.title_px = _wrap_title(self.title, self.w - 88 * u, 46 * u, self.title_weight, serif)
        self.box = T.boxes(self.w, self.h, bool(self.subtitle), len(self.title_lines))
        self.u = u
        x, y, w, h = [int(round(v)) for v in self.box["map"]]
        self.map_rect = (x, y, w, h)
        area.scale(1.08)
        ratio = w / float(h)
        if area.width() / area.height() < ratio:
            grow = area.height() * ratio - area.width()
            area = QgsRectangle(area.xMinimum() - grow / 2, area.yMinimum(), area.xMaximum() + grow / 2, area.yMaximum())
        else:
            grow = area.width() / ratio - area.height()
            area = QgsRectangle(area.xMinimum(), area.yMinimum() - grow / 2, area.xMaximum(), area.yMaximum() + grow / 2)
        self.extent = area
        d = QgsDistanceArea()
        d.setSourceCrs(self.crs, project.transformContext())
        d.setEllipsoid("WGS84")
        mid = area.center().y()
        try:
            metres = d.measureLine(QgsPointXY(area.center().x() - area.width() * 0.1, mid),
                                   QgsPointXY(area.center().x() + area.width() * 0.1, mid)) / 0.2
        except Exception:  # noqa: BLE001 - fuera del área de la proyección
            metres = 0.0
        self.metres_px = metres / w if metres == metres and metres > 0 else 0.0
        self.denominator = self.metres_px * self.dpi / 0.0254

    def _shown_box(self, lyr):
        """Extensión de lo que de verdad sale (si se pidió un periodo, no la de toda la capa)."""
        if len(self.shown_ids) >= max(lyr.featureCount(), 0):
            return lyr.extent()
        box = QgsRectangle()
        first = True
        for f in lyr.getFeatures(QgsFeatureRequest().setNoAttributes()):
            if f.id() in self.shown_ids and f.hasGeometry():
                b = f.geometry().boundingBox()
                if first:
                    box, first = QgsRectangle(b), False
                else:
                    box.combineExtentWith(b)
        return box

    # ------------------------------------------------------------------ capas de cada cuadro
    def _context(self):
        """(capas de abajo, capas de arriba, simbología extra, color de fondo)."""
        from . import map_design_tools as D
        st, k = self.st, self.k
        nodes = [n.layer() for n in QgsProject.instance().layerTreeRoot().findLayers() if n.layer() is not None]
        order = {ly.id(): i for i, ly in enumerate(nodes)}
        place = min(order.get(ly.id(), 0) for ly in self.members)
        poly = _enum(QgsWkbTypes, "GeometryType", "PolygonGeometry")
        moving_area = not _is_vector(self.lyr) or self.lyr.geometryType() == poly
        below, above, legend, basemap = [], [], [], False
        polygons = 0
        for ly in self._others():
            if _is_basemap(ly):
                basemap = True
                below.append(ly)
                continue
            if _is_vector(ly):
                if ly.renderer() is None:
                    continue
                area = ly.geometryType() == poly
                clone = _styled_clone(ly, st, self.key, k, self.lang, polygons, False)
                polygons += area
                if area and D._is_default(ly):               # acompaña: un tono neutro, sin competir con los datos
                    from qgis.core import QgsFillSymbol
                    clone.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({
                        "color": st["land"], "style": "no" if moving_area else "solid", "outline_color": st["land_line"]
                        if not moving_area else st["muted"], "outline_width": "%g" % (0.18 * k)})))
                self.temp_layers.append(clone)
                filled = area and not (moving_area and D._is_default(ly))
                if order.get(ly.id(), 0) < place and not (filled and not moving_area):
                    above.append(clone)
                else:
                    below.append(clone)
                if not (area and D._is_default(ly)):
                    legend.append((ly.name(), _legend_entries(clone, st["halo"])))
            else:
                if moving_area and not _is_vector(self.lyr):
                    continue                                 # otro ráster debajo no se vería
                if ly.bandCount() == 1 and ly.renderer() is not None and ly.renderer().type() == "singlebandgray" and \
                        S.is_elevation(ly.name()):
                    clone = ly.clone()
                    if D._hypsometric(clone, st, "m", self.lang):
                        shade = D._shade_layer(ly, max(self.denominator, 1.0), self.dark)
                        self.temp_layers += [clone] + ([shade] if shade else [])
                        below += ([shade] if shade else []) + [clone]
                        continue
                below.append(ly)
        color = st["map"]
        if self.denominator >= D.CONTEXT_FROM and not basemap:
            land = D._context_layers(st, k)
            self.private += land
            below += land
            if land:
                color = st["water"]
        return below, above, legend, color

    def _prepare(self):
        """Deja lista `self.draw(i)` → [capas] o el dibujo por partes."""
        st, k, lang = self.st, self.k, self.lang
        if self.kind == "bandas" or (self.kind == "capas" and not _is_vector(self.lyr)):
            pairs = [(self.lyr, b) for _w, b in self.items] if self.kind == "bandas" else [(ly, 1) for _w, ly in self.items]
            plain = all(ly.renderer() is not None and ly.renderer().type() in ("singlebandgray", "singlebandpseudocolor")
                        for ly, _b in pairs) or self.kind == "bandas"
            self.stack = []
            if plain and all(ly.bandCount() == 1 or self.kind == "bandas" for ly, _b in pairs):
                limits = _raster_range(pairs)
                if limits is None:
                    raise ToolError("Todas las fechas tienen el mismo valor: no hay cambio que mostrar.")
                names = "%s %s" % (self.cand["name"], self.lyr.name())
                default = st["ramp"] if "ramp" in st else ("#EDF3D3", "#B6DBB4", "#72BBAF", "#3B8A9E", "#26557F")
                if S.is_elevation(names):
                    default = st["relief"]
                colors = T.raster_ramp(names, default)
                styled = [ly for ly, _b in pairs if ly.renderer().type() == "singlebandpseudocolor"]
                if styled:
                    entry = _legend_entries(styled[-1], None)
                    if entry and entry[0][0] == "ramp":
                        colors = [c for _v, c in entry[0][1]]
                    elif entry:
                        plain = False
                if plain:
                    self.stack = [_raster_clone(ly, b, colors, *limits) for ly, b in pairs]
            if not self.stack:
                self.stack = [ly.clone() for ly, _b in pairs]
            self.temp_layers += self.stack
            self.data_legend = [(self._heading(), _legend_entries(self.stack[-1], None))]
            return
        if self.kind == "capas":
            value = None
            if self.value:
                value = [_field_name(ly, self.value) for _w, ly in self.items]
                numbers = []
                for (_w, ly), f in zip(self.items, value):
                    numbers += self._numbers(ly, f)
                breaks = T.pooled_breaks(numbers)
                colors = _class_colors(self.items[-1][1], st, self.key, breaks)
            self.stack = []
            for i, (_w, ly) in enumerate(self.items):
                clone = _styled_clone(ly, st, self.key, k, lang, 0, False)
                if value:
                    clone.setRenderer(_graduated(ly, value[i], breaks, colors, st, k, lang))
                self.stack.append(clone)
            self.temp_layers += self.stack
            entries = _legend_entries(self.stack[-1], None)
            if len(entries) == 1 and entries[0][0] == "symbol":
                entries = [("symbol", entries[0][1], self._heading())]
            self.data_legend = [(self._heading(), entries)]
            self.counts = [max(ly.featureCount(), 0) for _w, ly in self.items] if not value else None
            return
        lyr = self.lyr
        if self.kind == "columnas":
            numbers = []
            for _w, f in self.items:
                numbers += self._numbers(lyr, f)
            breaks = T.pooled_breaks(numbers)
            if len(breaks) < 2 or breaks[0] == breaks[-1]:
                raise ToolError("Las columnas de '%s' están vacías o tienen el mismo valor en todos los años." % lyr.name())
            colors = _class_colors(lyr, st, self.key, breaks)
            self.stack = []
            for _w, f in self.items:
                clone = lyr.clone()
                clone.setRenderer(_graduated(lyr, f, breaks, colors, st, k, lang))
                clone.setLabelsEnabled(False)
                self.stack.append(clone)
            self.temp_layers += self.stack
            self.data_legend = [(self._heading(), _legend_entries(self.stack[-1], None))]
            return
        # entidades con fecha: una copia en memoria que se llena con lo de cada cuadro
        req = QgsFeatureRequest()
        req.setFilterFids([])
        self.batch = lyr.materialize(req)
        clone = _styled_clone(lyr, st, self.key, k, lang, 0, True)
        renderer = clone.renderer().clone()
        if self.value:
            breaks = T.pooled_breaks(self._numbers(lyr, self.value))
            if len(breaks) < 2:
                raise ToolError("El campo '%s' no tiene valores en '%s'." % (self.value, lyr.name()))
            renderer = _graduated(lyr, self.value, breaks, _class_colors(lyr, st, self.key, breaks), st, k, lang)
        self.batch.setRenderer(renderer)
        self.batch.setOpacity(lyr.opacity())
        self.batch.setName(lyr.name())
        self.temp_layers.append(self.batch)
        self.by_parts = renderer.type() in SIMPLE and self.mode == "acumulado" and not self.interval
        entries = _legend_entries(self.batch, None)
        if len(entries) == 1 and entries[0][0] == "symbol":
            entries = [("symbol", entries[0][1], self._heading())]
        self.data_legend = [(self._heading(), entries)]
        self.feats = {}
        for f in lyr.getFeatures():
            if f.id() in self.shown_ids:
                g = QgsFeature(self.batch.fields())
                g.setGeometry(f.geometry())
                g.setAttributes(f.attributes()[:self.batch.fields().count()])
                self.feats[f.id()] = g

    def _heading(self):
        if self.kind == "columnas":
            return self.value_name or self.lyr.name()
        if self.value:
            i = self.lyr.fields().indexOf(self.value) if _is_vector(self.lyr) else -1
            return (self.lyr.attributeAlias(i) if i >= 0 else "") or self.value
        name = self.cand["name"] if self.kind == "capas" else self.lyr.name()
        return name[:1].upper() + name[1:] if len(name) > 4 else name.upper()

    def _numbers(self, lyr, field):
        i = lyr.fields().indexOf(field)
        req = QgsFeatureRequest().setSubsetOfAttributes([i])
        req.setFlags(_enum(QgsFeatureRequest, "Flag", "NoGeometry"))
        out = []
        for f in lyr.getFeatures(req):
            if self.kind == "fechas" and f.id() not in self.shown_ids:
                continue
            v = _to_py(f.attribute(i))
            if isinstance(v, (int, float)) and v == v:
                out.append(float(v))
        return out

    # ------------------------------------------------------------------ cuadros
    def _render(self, layers, color=None, labels=True):
        _x, _y, w, h = self.map_rect
        return _wait_render(layers, self.extent, self.crs, QSize(w, h), self.dpi, color, labels)

    def _fill(self, ids):
        dp = self.batch.dataProvider()
        dp.truncate()
        dp.addFeatures([self.feats[i] for i in ids if i in self.feats])
        self.batch.updateExtents()

    def _data_images(self):
        """Va dando [(imagen, opacidad)] de los datos de cada cuadro."""
        n = len(self.frames)
        if self.batch is None:
            for ly in self.stack:
                yield [(self._render([ly]), 1.0)]
            return
        if self.by_parts:
            past = _blank(QSize(self.map_rect[2], self.map_rect[3]))
            for i in range(n):
                if not self.enter[i]:
                    yield [(past, 0.62)]
                    continue
                self._fill(self.enter[i])
                fresh = self._render([self.batch], labels=False)
                yield [(past, 0.62), (fresh, 1.0)]
                p = QPainter(past)
                p.drawImage(0, 0, fresh)
                p.end()
            return
        live, last, same = {}, None, None
        for i in range(n):
            for fid in self.leave[i]:
                live.pop(fid, None)
            for fid in self.enter[i]:
                live[fid] = True
            ids = tuple(live)
            if ids != same:
                self._fill(ids)
                last, same = self._render([self.batch], labels=len(ids) <= 400), ids
            yield [(last, 1.0)]

    def _corner(self, w, h):
        """Esquina del mapa donde la simbología tapa menos datos."""
        _x, _y, mw, mh = self.map_rect
        pad = 14 * self.u
        spots = {"bl": (pad, mh - h - pad), "br": (mw - w - pad, mh - h - pad), "tl": (pad, pad)}
        if not _is_vector(self.lyr):
            return spots["bl"]
        t = QgsCoordinateTransform(self.lyr.crs(), self.crs, QgsProject.instance())
        px = self.extent.width() / mw
        hits = {}
        for name, (a, b) in spots.items():
            r = QgsRectangle(self.extent.xMinimum() + a * px, self.extent.yMaximum() - (b + h) * px,
                             self.extent.xMinimum() + (a + w) * px, self.extent.yMaximum() - b * px)
            try:
                back = t.transformBoundingBox(r, _enum(QgsCoordinateTransform, "TransformDirection", "ReverseTransform"))
            except Exception:  # noqa: BLE001 - la esquina cae fuera de la proyección: ahí no hay datos
                hits[name] = 0
                continue
            req = QgsFeatureRequest(back)
            req.setNoAttributes()
            req.setLimit(20000)
            zone = _geometry(back)
            hits[name] = sum(1 for f in self.lyr.getFeatures(req) if f.geometry().intersects(zone))
        return spots[min(("bl", "br", "tl"), key=lambda c: hits[c])]

    def _page(self, extra):
        """Lo que no cambia: hoja, título, simbología, escala, norte y fuente (dos imágenes: atrás y encima del mapa)."""
        st, u, b = self.st, self.u, self.box
        page = QImage(self.w, self.h, _enum(QImage, "Format", "Format_RGB32"))
        page.fill(QColor(st["page"]))
        p = _painter(page)
        _no_pen(p)
        p.setBrush(QColor(st["accent"]))
        p.drawRect(_rect(b["accent"]))
        x, y, w, _h = b["title"]
        for i, line in enumerate(self.title_lines):
            _write(p, (x, y + i * self.title_px * 1.16, w, self.title_px * 1.5), line, self.title_px, st["ink"],
                   self.title_weight, st["title"])
        if self.subtitle:
            _write(p, b["subtitle"], self.subtitle, 25 * u, st["muted"])
        if self.source:
            _write(p, b["source"], self.source, 20 * u, st["muted"], middle=True)
        limit = max(4, int((b["legend"][3] if b["side"] else self.map_rect[3] * 0.36) / (40 * u)))
        legend = _Legend(self.data_legend + extra, st, u, self.lang, (b["legend"][2] if b["side"] else
                                                                     self.map_rect[2] * 0.42), min(limit, 14))
        if b["side"]:
            legend.draw(p, b["legend"][0], b["legend"][1], self.dpi)
            self._scale(p, b["scale"][0], b["scale"][1], b["scale"][2] * 0.6)
        p.end()
        over = _blank(QSize(self.map_rect[2], self.map_rect[3]))
        p = _painter(over)
        mw, mh = self.map_rect[2:]
        if not b["side"]:
            pad = 16 * u
            w, h = legend.width + 2 * pad, legend.height + 2 * pad - 4 * u
            cx, cy = self._corner(w, h)
            card = QColor(st["page"])
            card.setAlpha(225)
            _no_pen(p)
            p.setBrush(card)
            p.drawRoundedRect(QRectF(cx, cy, w, h), 8 * u, 8 * u)
            legend.draw(p, cx + pad, cy + pad, self.dpi)
            bw = 190 * u
            sx = mw - bw - 40 * u if cx < mw / 2 else 14 * u
            p.setBrush(card)
            _no_pen(p)
            if self.metres_px:
                p.drawRoundedRect(QRectF(sx, mh - 62 * u, bw + 26 * u, 48 * u), 8 * u, 8 * u)
                self._scale(p, sx + 13 * u, mh - 56 * u, bw)
        self._north(p, mw - 40 * u, 20 * u)
        p.setBrush(QColor(0, 0, 0, 0))
        p.setPen(QPen(QColor(st["ink"] if st["title"] == "serif" else st["rule"]), max(1.0, 1.5 * u)))
        p.drawRect(QRectF(0.5, 0.5, mw - 1, mh - 1))
        p.end()
        return page, over

    def _scale(self, p, x, y, width):
        if not self.metres_px:
            return
        u, st = self.u, self.st
        seg = norma.bar_segment(width * self.metres_px, 2)
        px = seg / self.metres_px
        km = seg >= 1000
        _no_pen(p)
        p.setBrush(QColor(st["ink"]))
        p.drawRect(QRectF(x, y + 27 * u, px, 6 * u))
        p.setBrush(QColor(st["north"][1]))
        p.drawRect(QRectF(x + px, y + 27 * u, px, 6 * u))
        total = seg * 2 / (1000.0 if km else 1.0)
        text = "%s %s" % (_short_number(total, self.lang), "km" if km else "m")
        _write(p, (x, y - 2 * u, width, 30 * u), text, 23 * u, st["ink"], "Medium")

    def _north(self, p, x, y):
        """Flecha de dos tonos girada hacia el norte verdadero en el centro del mapa."""
        u = self.u
        c = self.extent.center()
        angle = 0.0
        try:
            t = QgsCoordinateTransform(self.crs, QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance())
            w = t.transform(c)
            up = t.transform(QgsPointXY(w.x(), min(w.y() + 0.05, 89.9)),
                             _enum(QgsCoordinateTransform, "TransformDirection", "ReverseTransform"))
            import math
            angle = math.degrees(math.atan2(up.x() - c.x(), up.y() - c.y()))
        except Exception:  # noqa: BLE001
            pass
        p.save()
        p.translate(x, y + 24 * u)
        p.rotate(angle)
        _no_pen(p)
        for side, color in ((-1, self.st["north"][0]), (1, self.st["north"][1])):
            p.setBrush(QColor(color))
            p.drawPolygon(QPolygonF([QPointF(0, -22 * u), QPointF(side * 13 * u, 20 * u), QPointF(0, 11 * u)]))
        p.restore()

    def _timeline(self, p, i):
        """Línea de tiempo: barras con lo que pasó en cada cuadro, o puntos si hay un valor por fecha."""
        st, u, n = self.st, self.u, len(self.frames)
        x, y, w, h = self.box["timeline"]
        base = y + h - 38 * u
        p.setPen(QPen(QColor(st["rule"]), 2 * u))
        p.drawLine(QPointF(x, base), QPointF(x + w, base))
        _no_pen(p)
        accent, rule = QColor(st["accent"]), QColor(st["rule"])
        soft = QColor(accent)
        soft.setAlpha(120)
        if self.batch is not None:
            top = float(max(self.counts) or 1)
            slot = w / float(n)
            centers = [x + slot * (j + 0.5) for j in range(n)]
            for j, c in enumerate(self.counts):
                bar = max(2 * u if c else 0, (h - 44 * u) * c / top)
                p.setBrush(accent if j == i else soft if j < i else rule)
                gap = min(3 * u, slot * 0.2)
                p.drawRect(QRectF(x + slot * j + gap / 2, base - bar, max(slot - gap, 1), bar))
            p.setBrush(accent)
            p.drawRect(QRectF(x, base - u, slot * (i + 1), 3 * u))
        else:
            first, span = self.frames[0][0], (self.frames[-1][0] - self.frames[0][0]).total_seconds() or 1.0
            pad = 40 * u
            centers = [x + pad + (w - 2 * pad) * (f[0] - first).total_seconds() / span for f in self.frames]
            p.setBrush(accent)
            p.drawRect(QRectF(x, base - u, centers[i] - x, 3 * u))
            for j, c in enumerate(centers):
                r = (11 if j == i else 6) * u
                p.setBrush(accent if j <= i else rule)
                p.drawEllipse(QPointF(c, base), r, r)
        # etiquetas repartidas que no se enciman; la del cuadro actual ya está arriba en grande
        fm = QFontMetricsF(_font(22 * u))
        used = []
        want = [0, n - 1] + [int(round(j * (n - 1) / 6.0)) for j in range(1, 6)] + (list(range(n)) if n <= 14 else [])
        for j in want:
            wide = fm.horizontalAdvance(self.ticks[j])
            left = min(max(centers[j] - wide / 2, x), x + w - wide)
            if all(left > b + 16 * u or left + wide < a - 16 * u for a, b in used):
                used.append((left, left + wide))
                _write(p, (left, base + 8 * u, wide + 4 * u, 30 * u), self.ticks[j], 22 * u, st["muted"], shrink=False)

    def _count_text(self, i):
        t = T.texts(self.lang)
        if self.counts is None or self.value:
            return ""
        if self.batch is None:
            return t["period"] % S.number(self.counts[i], self.lang)
        if self.interval and self.mode != "acumulado":
            live = sum(len(e) for e in self.enter[:i + 1]) - sum(len(e) for e in self.leave[:i + 1])
            return t["active"] % S.number(live, self.lang)
        if self.mode == "periodo":
            return t["period"] % S.number(self.counts[i], self.lang)
        return t["total"] % S.number(sum(self.counts[:i + 1]), self.lang)

    def run(self, seconds, speed):
        # símbolos y medidas para el tamaño del cuadro
        self.by_parts = False
        out = self._paths()
        exe = self._ffmpeg()
        self._prepare()
        below, above, extra, color = self._context()
        back = self._render(below, color) if below else None
        if back is None:
            back = _blank(QSize(*self.map_rect[2:]))
            back.fill(QColor(color))
        front = self._render(above) if above else None
        page, over = self._page(extra)
        n = len(self.frames)
        each = T.seconds_per_frame(n, seconds, speed or 1.0)
        hold = max(1, int(round(min(2.0, 0.2 * seconds) / each))) if seconds else max(1, int(round(2.0 / each)))
        if seconds:                                          # la pausa final cuenta dentro de lo que pidió
            each = T.seconds_per_frame(n + hold - 1, seconds)
        smooth = any(not _is_vector(ly) for ly in self.members + below if not ly.customProperty(INSET_TAG))
        writers = self._writers(out, exe, each, smooth)
        x, y, w, h = self.map_rect
        ok = False
        cover = None
        try:
            for i, parts in enumerate(self._data_images()):
                if background.cancel_requested():
                    raise background.Cancelled()
                img = page.copy()
                p = _painter(img)
                p.drawImage(x, y, back)
                for part, opacity in parts:
                    p.setOpacity(opacity)
                    p.drawImage(x, y, part)
                p.setOpacity(1.0)
                if front is not None:
                    p.drawImage(x, y, front)
                p.drawImage(x, y, over)
                b = self.box
                _write(p, b["date"], self.labels[i], 66 * self.u, self.st["accent"], "Bold" if self.st["title"] == "sans"
                       else "DemiBold", self.st["title"], middle=True)
                text = self._count_text(i)
                if text:
                    _write(p, b["counter"], text, 30 * self.u, self.st["muted"], "Medium", right=not b["side"])
                self._timeline(p, i)
                p.end()
                self._send(writers, img, hold if i == n - 1 else 1)
                background._notify(100.0 * (i + 1) / n * 0.95, "Cuadro %d de %d" % (i + 1, n))
                cover = img
            background._notify(97.0, "Guardando el archivo")
            for wr, _scale in writers:
                wr.close()
            ok = True
        except X.ExportError as exc:
            raise ToolError(str(exc))
        finally:
            if not ok:
                for wr, _scale in writers:
                    try:
                        wr.abort()
                    except Exception:  # noqa: BLE001 - ya se cerró
                        pass
        still = os.path.splitext(out[0])[0] + "_portada.png"
        if not cover.save(still):
            still = None
        return self._report(out, each * (n + hold - 1), still)

    def _paths(self):
        """Rutas de salida que no pisan nada: la que pidió, la carpeta de resultados o Animaciones en Descargas."""
        if self.asked:
            base, ext = os.path.splitext(os.path.expanduser(str(self.asked)))
            if ext.lower() not in (".gif", ".mp4"):
                base = str(self.asked)
            folder = os.path.dirname(base) or os.getcwd()
            if not os.path.isdir(folder):
                raise ToolError("No existe la carpeta '%s'." % folder)
        else:
            folder = QgsProject.instance().readEntry("owen", "output_folder", "")[0]
            if not folder or not os.path.isdir(folder):
                from ..core import settings
                root = settings.download_dir()
                if not root or not os.path.isdir(root):
                    root = QgsProject.instance().homePath() or os.path.join(os.path.expanduser("~"), "Documents")
                    root = root if os.path.isdir(root) else os.path.expanduser("~")
                folder = os.path.join(root, "Animaciones")
                os.makedirs(folder, exist_ok=True)
            slug = re.sub(r"[^\w\-]+", "_", normalize(self.title)).strip("_")[:60] or "animacion"
            base = os.path.join(folder, slug)
        free, i = base, 2
        while any(os.path.exists("%s.%s" % (free, f)) for f in self.formats):
            free, i = "%s_%d" % (base, i), i + 1
        return ["%s.%s" % (free, f) for f in self.formats]

    def _ffmpeg(self):
        need = "mp4" in self.formats or not X.has_pillow()
        if not need:
            return None
        from ..core import settings
        folder = os.path.join(settings.data_dir(), "ffmpeg")
        exe = X.find_ffmpeg(folder)
        if exe:
            return exe
        mb = X.WHEELS[X.system_key()][2]
        text = "Bajando ffmpeg para hacer videos (%d MB, sólo esta vez)" % mb
        try:
            return background.run_function(lambda progress, canceled: X.install_ffmpeg(
                folder, lambda _l, done, total: progress(100.0 * done / total if total else 0, text), canceled), text)
        except background.Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - sin Internet o sin permiso: que al menos salga el GIF
            if background.cancel_requested():
                raise background.Cancelled()
            if not X.has_pillow():
                raise ToolError("Para guardar la animación necesito bajar ffmpeg una vez y no pude: %s" % exc)
            self.formats = ["gif"]
            self.notes.append("No pude bajar ffmpeg, que hace falta para el video; te dejé un GIF. Con Internet vuelve a "
                              "pedir el video.")
            return None

    def _writers(self, out, exe, each, smooth):
        """[(escritor, tamaño o None)]: con los dos formatos, el GIF sale a la mitad del video."""
        rows = []
        kept = [p for p in out if p.rsplit(".", 1)[-1] in self.formats]
        if not kept:                                         # pidió video pero sólo se pudo el GIF
            kept = [os.path.splitext(out[0])[0] + ".gif"]
            i = 2
            while os.path.exists(kept[0]):
                kept, i = ["%s_%d.gif" % (os.path.splitext(out[0])[0], i)], i + 1
        out[:] = kept
        for path in out:
            size = (self.w, self.h)
            if path.endswith(".gif") and min(size) > 720:
                size = (960, 540) if self.w > self.h else (720, 720) if self.w == self.h else (540, 960)
            if path.endswith(".gif") and X.has_pillow():
                wr = X.PillowGif(path, size, each, smooth)
            else:
                wr = X.FFmpegWriter(exe, path, size, each)
            rows.append((wr, size))
        return rows

    def _send(self, writers, img, times):
        fmt = _enum(QImage, "Format", "Format_RGB888")
        for wr, size in writers:
            one = img
            if size != (self.w, self.h):
                one = img.scaled(size[0], size[1], getattr(Qt, "IgnoreAspectRatio", None) or Qt.AspectRatioMode.IgnoreAspectRatio,
                                 getattr(Qt, "SmoothTransformation", None) or Qt.TransformationMode.SmoothTransformation)
            one = one.convertToFormat(fmt)
            bits = one.constBits()
            bits.setsize(one.bytesPerLine() * one.height())
            raw, line = bytes(bits), size[0] * 3
            if one.bytesPerLine() != line:                   # Qt rellena cada renglón a múltiplos de 4
                raw = b"".join(raw[r * one.bytesPerLine():r * one.bytesPerLine() + line] for r in range(size[1]))
            wr.add(raw, times)

    def _report(self, out, seconds, still):
        kinds = " y ".join({"gif": "GIF", "mp4": "video"}[p.rsplit(".", 1)[-1]] for p in out)
        what = self.cand["name"] if self.kind == "capas" else self.lyr.name()
        lines = ["Hice el %s de '%s': %d cuadros, de %s a %s, dura %s segundos." % (
            kinds, what, len(self.frames), self.labels[0], self.labels[-1], S.number(seconds, "es"))]
        if self.kind == "fechas":
            lines.append("Cada cuadro es un periodo (%s)." % T.step_text(self.step) if self.mode == "periodo" else
                         "Cada cuadro avanza un paso (%s): lo nuevo se ve más fuerte y lo anterior se queda más tenue."
                         % T.step_text(self.step) if self.by_parts else
                         "Cada cuadro avanza un paso (%s)." % T.step_text(self.step))
        elif self.value_name or self.value:
            lines.append("Los colores significan lo mismo en todos los cuadros.")
        for p in out:
            lines.append("Archivo: %s (%.1f MB)" % (p, os.path.getsize(p) / 1048576.0))
        lines += self.notes
        if not self.known_source:
            lines.append("No reconocí la fuente de los datos: dime por ejemplo «repite el GIF con fuente: INEGI».")
        result = {"message": "\n".join(lines), "path": out[0], "paths": out, "frames": len(self.frames),
                  "seconds": round(seconds, 1), "mode": self.mode, "labels": [self.labels[0], self.labels[-1]]}
        if still:
            result["image"] = still
        return result

    def clean(self):
        project = QgsProject.instance()
        for ly in self.private:
            try:
                if project.mapLayer(ly.id()) is not None:
                    project.removeMapLayer(ly.id())
            except RuntimeError:
                pass
        self.temp_layers = []


def _geometry(rect):
    from qgis.core import QgsGeometry
    return QgsGeometry.fromRect(rect)


def _painter(img):
    p = QPainter(img)
    for name in ("Antialiasing", "TextAntialiasing", "SmoothPixmapTransform"):
        p.setRenderHint(getattr(QPainter, name, None) or getattr(QPainter.RenderHint, name), True)
    return p
