"""Simbología de ArcGIS Pro (CIM) → simbología de QGIS (2.57.0). Escrito desde la especificación pública del CIM de Esri.

`apply_style(capa, definición)` pone símbolos, clases, rampas, etiquetas, transparencia y escalas, y devuelve la lista de lo
que no tiene equivalente (así Owen lo dice en vez de callarlo). Los marcadores dibujados con vectores se pasan a SVG dentro
del propio símbolo. Medidas en puntos, como en ArcGIS."""

import base64
import math

from qgis.core import (QgsCategorizedSymbolRenderer, QgsCentroidFillSymbolLayer,
                       QgsColorRampShader, QgsFillSymbol, QgsFontMarkerSymbolLayer, QgsGradientColorRamp, QgsGradientStop,
                       QgsGraduatedSymbolRenderer, QgsHeatmapRenderer, QgsLinePatternFillSymbolLayer, QgsLineSymbol,
                       QgsMarkerLineSymbolLayer, QgsMarkerSymbol, QgsMultiBandColorRenderer, QgsPalLayerSettings,
                       QgsPalettedRasterRenderer, QgsPointPatternFillSymbolLayer, QgsProperty, QgsRasterMarkerSymbolLayer,
                       QgsRasterFillSymbolLayer, QgsRasterShader, QgsRendererCategory, QgsRendererRange, QgsRuleBasedLabeling,
                       QgsSimpleFillSymbolLayer, QgsSimpleLineSymbolLayer, QgsSimpleMarkerSymbolLayer, QgsSingleBandPseudoColorRenderer,
                       QgsSingleSymbolRenderer, QgsSvgMarkerSymbolLayer, QgsTextBufferSettings, QgsTextFormat,
                       QgsUnitTypes, QgsVectorLayerSimpleLabeling, QgsWkbTypes)
from qgis.PyQt.QtCore import QPointF, Qt
from qgis.PyQt.QtGui import QColor, QFont, QFontDatabase

from ..core import arcgis as cim

PT = QgsUnitTypes.RenderPoints


def _qt(group, name):
    return getattr(getattr(Qt, group, Qt), name)


NO_PEN, NO_BRUSH = _qt("PenStyle", "NoPen"), _qt("BrushStyle", "NoBrush")


def qcolor(c, alpha=1.0):
    r, g, b, a = cim.color(c)
    return QColor(r, g, b, int(round(a * alpha)))


def _num(d, key, default=0.0):
    try:
        return float(d.get(key, default) if d.get(key) is not None else default)
    except (TypeError, ValueError):
        return default


def _layers(symbol):
    """Capas del símbolo encendidas, de abajo a arriba (ArcGIS las guarda al revés)."""
    return [l for l in reversed(cim.items((symbol or {}).get("symbolLayers"))) if isinstance(l, dict) and l.get("enable", True)]


def _symbol_of(ref):
    """CIMSymbolReference → CIMSymbol."""
    return (ref or {}).get("symbol") if isinstance((ref or {}).get("symbol"), dict) else (ref or {})



def _build(cls, parts):
    """Símbolo con esas capas. cls(parts) no siempre pasa las capas a C++ en QGIS 3.28: Python las borraba y QGIS se
    cerraba al copiar el símbolo; appendSymbolLayer sí las entrega."""
    out = cls.createSimple({})
    while out.symbolLayerCount():
        out.deleteSymbolLayer(0)
    for part in parts:
        out.appendSymbolLayer(part)
    return out

class Converter:
    def __init__(self):
        self.notes = []

    def note(self, text):
        if text not in self.notes:
            self.notes.append(text)

    # ---------------------------------------------------------------- símbolos
    def symbol(self, ref, geometry):
        """Símbolo de QGIS para puntos, líneas o polígonos."""
        s = _symbol_of(ref)
        cls = {QgsWkbTypes.PointGeometry: QgsMarkerSymbol, QgsWkbTypes.LineGeometry: QgsLineSymbol}.get(geometry, QgsFillSymbol)
        maker = {QgsMarkerSymbol: self.marker, QgsLineSymbol: self.line, QgsFillSymbol: self.fill}[cls]
        parts = []
        for layer in _layers(s):
            sl = maker(layer)
            if sl is not None:
                parts.append(sl)
        if not parts:
            if cls is QgsFillSymbol:
                parts = [QgsSimpleFillSymbolLayer(QColor(0, 0, 0, 0), NO_BRUSH, QColor(0, 0, 0, 0), NO_PEN)]
            else:
                return cls.createSimple({})
        # cls(parts) no siempre pasa las capas a C++ en QGIS 3.28: Python las borraba y QGIS se cerraba al copiar el símbolo
        out = _build(cls, parts)
        if cls is QgsMarkerSymbol and _num(s, "angle"):
            out.setAngle(-_num(s, "angle"))
        return out

    def stroke(self, layer):
        out = QgsSimpleLineSymbolLayer(qcolor(layer.get("color")), _num(layer, "width", 1.0))
        out.setWidthUnit(PT)
        cap = {"Butt": "FlatCap", "Square": "SquareCap"}.get(layer.get("capStyle"), "RoundCap")
        join = {"Miter": "MiterJoin", "Bevel": "BevelJoin"}.get(layer.get("joinStyle"), "RoundJoin")
        out.setPenCapStyle(_qt("PenCapStyle", cap))
        out.setPenJoinStyle(_qt("PenJoinStyle", join))
        for effect in cim.items(layer.get("effects")):
            kind = cim.kind_of(effect)
            if kind == "CIMGeometricEffectDashes":
                dash = [max(0.01, float(v)) for v in cim.items(effect.get("dashTemplate"))]
                if dash:
                    out.setUseCustomDashPattern(True)
                    out.setCustomDashPatternUnit(PT)
                    out.setCustomDashVector(dash if len(dash) % 2 == 0 else dash * 2)
            elif kind == "CIMGeometricEffectOffset":
                out.setOffset(-_num(effect, "offset"))
                out.setOffsetUnit(PT)
            elif kind:
                self.note("un efecto de línea (%s)" % kind.replace("CIMGeometricEffect", ""))
        if out.color().alpha() == 0 or out.width() == 0:
            out.setPenStyle(NO_PEN)
        return out

    def line(self, layer):
        kind = cim.kind_of(layer)
        if kind in ("CIMSolidStroke", "CIMGradientStroke", "CIMPictureStroke"):
            if kind != "CIMSolidStroke":
                self.note("líneas con degradado o imagen (quedaron de un color)")
                stops = cim.ramp(layer.get("colorRamp") or {})
                if stops:
                    r, g, b, a = stops[len(stops) // 2][1]
                    layer = dict(layer, color={"type": "CIMRGBColor", "values": [r, g, b, a / 2.55]})
            return self.stroke(layer)
        if "Marker" in kind:
            sub = self.marker(layer)
            if sub is None:
                return None
            place = layer.get("markerPlacement") or {}
            how = cim.kind_of(place)
            template = [float(v) for v in cim.items(place.get("placementTemplate"))]
            out = QgsMarkerLineSymbolLayer(place.get("angleToLine", True) is not False, sum(template) / len(template) if template else 20.0)
            out.setIntervalUnit(PT)
            P = getattr(QgsMarkerLineSymbolLayer, "Placement", None)
            spot = None
            if how == "CIMMarkerPlacementAtExtremities":
                spot = {"JustBegin": "FirstVertex", "JustEnd": "LastVertex"}.get(place.get("extremityPlacement"), "FirstVertex")
            elif how in ("CIMMarkerPlacementAtRatioPositions", "CIMMarkerPlacementOnLine"):
                ratios = [float(v) for v in cim.items(place.get("positionArray"))] or [0.5]
                spot = "FirstVertex" if ratios[0] <= 0.01 else "LastVertex" if ratios[0] >= 0.99 else "CentralPoint"
            elif how == "CIMMarkerPlacementOnVertices":
                spot = "Vertex"
            if spot:
                try:
                    from qgis.core import Qgis
                    out.setPlacements(getattr(Qgis.MarkerLinePlacement, spot))
                except (AttributeError, TypeError):
                    out.setPlacement(getattr(P or QgsMarkerLineSymbolLayer, spot))
            out.setSubSymbol(_build(QgsMarkerSymbol, [sub]))
            return out
        if "Fill" in kind:
            return None
        self.note("símbolo de línea %s" % kind.replace("CIM", ""))
        return None

    def fill(self, layer):
        kind = cim.kind_of(layer)
        if kind == "CIMSolidFill":
            return QgsSimpleFillSymbolLayer(qcolor(layer.get("color")), _qt("BrushStyle", "SolidPattern"), QColor(0, 0, 0, 0), NO_PEN)
        if kind in ("CIMSolidStroke", "CIMGradientStroke", "CIMPictureStroke"):
            return self.line(layer)
        if kind == "CIMHatchFill":
            out = QgsLinePatternFillSymbolLayer()
            out.setLineAngle(_num(layer, "rotation"))
            out.setDistance(max(0.1, _num(layer, "separation", 5.0)))
            out.setDistanceUnit(PT)
            out.setOffset(_num(layer, "offsetX"))
            out.setOffsetUnit(PT)
            out.setSubSymbol(self.symbol(layer.get("lineSymbol"), QgsWkbTypes.LineGeometry))
            return out
        if kind == "CIMGradientFill":
            stops = cim.ramp(layer.get("colorRamp") or {})
            if not stops:
                return None
            from qgis.core import QgsGradientFillSymbolLayer
            out = QgsGradientFillSymbolLayer(QColor(*stops[0][1]), QColor(*stops[-1][1]))
            scope = getattr(QgsGradientFillSymbolLayer, "GradientType", QgsGradientFillSymbolLayer)
            if layer.get("gradientMethod") in ("Circular", "Buffered", "Rectangular"):
                out.setGradientType(scope.Radial)
            out.setAngle(-_num(layer, "angle"))
            return out
        if kind == "CIMPictureFill":
            data = self._picture(layer)
            if data is None:
                return None
            out = QgsRasterFillSymbolLayer(data)
            out.setWidth(_num(layer, "height", 24.0) or 24.0)
            out.setWidthUnit(PT)
            return out
        if "Marker" in kind:
            sub = self.marker(layer)
            if sub is None:
                return None
            place = layer.get("markerPlacement") or {}
            if cim.kind_of(place) in ("CIMMarkerPlacementInsidePolygon",):
                out = QgsPointPatternFillSymbolLayer()
                x, y = _num(place, "stepX", 10.0) or 10.0, _num(place, "stepY", 10.0) or 10.0
                out.setDistanceX(x)
                out.setDistanceY(y)
                out.setDistanceXUnit(PT)
                out.setDistanceYUnit(PT)
                if place.get("shiftOddRows"):
                    out.setDisplacementX(x / 2)
                    out.setDisplacementXUnit(PT)
                if place.get("gridType") == "Random":
                    self.note("relleno de puntos al azar (quedó en rejilla)")
            else:
                out = QgsCentroidFillSymbolLayer()
            out.setSubSymbol(_build(QgsMarkerSymbol, [sub]))
            return out
        self.note("relleno %s" % kind.replace("CIM", ""))
        return None

    def marker(self, layer):
        kind = cim.kind_of(layer)
        size = _num(layer, "size", 6.0) or 6.0
        if kind == "CIMVectorMarker":
            out = self._vector_marker(layer, size)
        elif kind == "CIMCharacterMarker":
            out = self._character(layer, size)
        elif kind == "CIMPictureMarker":
            data = self._picture(layer)
            out = QgsRasterMarkerSymbolLayer(data) if data else None
            if out is not None:
                out.setSize(size)
        elif kind in ("CIMSolidFill", "CIMSolidStroke"):
            return None
        else:
            self.note("marcador %s" % kind.replace("CIM", ""))
            out = QgsSimpleMarkerSymbolLayer()
            out.setSize(size)
        if out is None:
            return None
        out.setSizeUnit(PT)
        out.setAngle(-_num(layer, "rotation"))
        if _num(layer, "offsetX") or _num(layer, "offsetY"):
            out.setOffset(QPointF(_num(layer, "offsetX"), -_num(layer, "offsetY")))
            out.setOffsetUnit(PT)
        return out

    def _picture(self, layer):
        url = str(layer.get("url") or layer.get("pictureURL") or "")
        if url.startswith("data:") and ";base64," in url:
            head, data = url.split(";base64,", 1)
            if "emf" in head.lower():
                self.note("una imagen EMF")
                return None
            return "base64:" + data
        self.note("una imagen que no viene dentro del archivo")
        return None

    def _character(self, layer, size):
        family, index = str(layer.get("fontFamilyName") or ""), int(_num(layer, "characterIndex", 33))
        color, border = QColor(60, 60, 60), None
        for l in _layers(_symbol_of({"symbol": layer.get("symbol")})):
            if cim.kind_of(l) == "CIMSolidFill":
                color = qcolor(l.get("color"))
            elif cim.kind_of(l) == "CIMSolidStroke":
                border = l
        try:
            families = QFontDatabase.families()          # Qt 6
        except TypeError:
            families = QFontDatabase().families()        # Qt 5
        shape = {33: "circle", 34: "square", 35: "triangle", 36: "pentagon", 37: "hexagon", 40: "circle", 41: "square",
                 42: "triangle", 94: "star", 72: "star"}.get(index) if family == "ESRI Default Marker" else None
        if shape or family not in families:
            if not shape:
                self.note("un símbolo de la letra «%s», que no está instalada" % family)
            out = QgsSimpleMarkerSymbolLayer()
            out.setShape(QgsSimpleMarkerSymbolLayer.decodeShape(shape or "circle")[0])
            out.setSize(size * 0.75)
            out.setColor(color)
            if border:
                out.setStrokeColor(qcolor(border.get("color")))
                out.setStrokeWidth(_num(border, "width"))
                out.setStrokeWidthUnit(PT)
            else:
                out.setStrokeStyle(NO_PEN)
            return out
        out = QgsFontMarkerSymbolLayer(family, chr(index), size, color)
        if border:
            out.setStrokeColor(qcolor(border.get("color")))
            out.setStrokeWidth(_num(border, "width"))
            out.setStrokeWidthUnit(PT)
        return out

    # ------------------------------------------------- marcadores dibujados → SVG
    def _vector_marker(self, layer, size):
        frame = layer.get("frame") or {}
        graphics = cim.items(layer.get("markerGraphics"))
        x0, y0 = _num(frame, "xmin", _num(frame, "xMin")), _num(frame, "ymin", _num(frame, "yMin"))
        x1, y1 = _num(frame, "xmax", _num(frame, "xMax")), _num(frame, "ymax", _num(frame, "yMax"))
        if x1 <= x0 or y1 <= y0:
            x0, y0, x1, y1 = -5.0, -5.0, 5.0, 5.0
        k = (y1 - y0) / size                     # unidades del dibujo por punto
        body, margin = [], 0.0
        for g in reversed(graphics):
            geom = g.get("geometry") or {}
            path = _svg_path(geom)
            symbol = g.get("symbol") or {}
            if not path:
                if geom.get("x") is not None or g.get("textString"):
                    self.note("texto dentro de un marcador")
                continue
            for l in _layers(symbol):
                kind = cim.kind_of(l)
                if kind == "CIMSolidFill" and (geom.get("rings") or geom.get("curveRings")):
                    r, gg, b, a = cim.color(l.get("color"))
                    body.append('<path d="%s" fill="rgb(%d,%d,%d)" fill-opacity="%.3f" fill-rule="evenodd" stroke="none"/>' % (
                        path, r, gg, b, a / 255))
                elif kind == "CIMSolidStroke":
                    r, gg, b, a = cim.color(l.get("color"))
                    w = _num(l, "width", 1.0) * (k if layer.get("scaleSymbolsProportionally") is not True else 1.0)
                    margin = max(margin, w / 2)
                    body.append('<path d="%s" fill="none" stroke="rgb(%d,%d,%d)" stroke-opacity="%.3f" stroke-width="%.4f" '
                                'stroke-linejoin="round"/>' % (path, r, gg, b, a / 255, w))
        if not body:
            return None
        half = max(x1 - x0, y1 - y0) / 2 + margin
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" viewBox="%.4f %.4f %.4f %.4f">%s</svg>' % (
            cx - half, -cy - half, 2 * half, 2 * half, "".join(body)))
        out = QgsSvgMarkerSymbolLayer("base64:" + base64.b64encode(svg.encode("utf-8")).decode("ascii"))
        out.setSize(2 * half / k)
        return out

    # ---------------------------------------------------------------- renderizadores
    def renderer(self, r, layer):
        """Renderizador de QGIS o None si no tiene equivalente."""
        kind, geometry = cim.kind_of(r), layer.geometryType()
        fields = [f.name() for f in layer.fields()]
        if kind == "CIMSimpleRenderer":
            return self._rotate(QgsSingleSymbolRenderer(self.symbol(r.get("symbol"), geometry)), r, fields)
        if kind == "CIMUniqueValueRenderer":
            return self._rotate(self._unique(r, geometry, layer), r, fields)
        if kind == "CIMClassBreaksRenderer":
            return self._rotate(self._breaks(r, geometry, fields), r, fields)
        if kind == "CIMProportionalRenderer":
            return self._proportional(r, geometry, fields)
        if kind == "CIMHeatMapRenderer" and geometry == QgsWkbTypes.PointGeometry:
            out = QgsHeatmapRenderer()
            out.setRadius(_num(r, "radius", 20.0) or 20.0)
            out.setRadiusUnit(PT)
            stops = cim.ramp(r.get("colorScheme") or r.get("colorRamp") or {})
            if len(stops) > 1:
                out.setColorRamp(_gradient(stops))
            return out
        names = {"CIMDotDensityRenderer": "densidad de puntos", "CIMChartRenderer": "gráficas en el mapa",
                 "CIMDictionaryRenderer": "símbolos de diccionario", "CIMRepresentationRenderer": "representaciones cartográficas"}
        self.note("la simbología de %s" % names.get(kind, kind.replace("CIM", "") or "esta capa"))
        return None

    def _unique(self, r, geometry, layer):
        fields = [f.name() for f in layer.fields()]
        wanted = [str(f) for f in cim.items(r.get("fields"))]
        found = [cim.match_field(f, fields) for f in wanted]
        if not wanted and r.get("valueExpressionInfo"):
            f = cim.expression((r["valueExpressionInfo"] or {}).get("expression"), "Arcade", fields)
            wanted, found = ["expr"], [f] if f else [None]
        else:
            f = None
        if not found or None in found:
            self.note("las categorías usan el campo «%s», que la capa no tiene" % ", ".join(
                w for w, g in zip(wanted, found) if g is None))
            return None
        if len(found) == 1:
            attribute = f or found[0]
        else:
            attribute = " || '|' || ".join("coalesce(\"%s\", '<Null>')" % x for x in found)
        numeric = len(found) == 1 and not f and layer.fields().field(found[0]).isNumeric()
        cats = []
        for group in cim.items(r.get("groups")):
            for c in cim.items(group.get("classes")):
                values = []
                for v in cim.items(c.get("values")):
                    fv = [str(x) for x in cim.items(v.get("fieldValues"))] if isinstance(v, dict) else [str(v)]
                    if len(found) > 1:
                        values.append("|".join(fv))
                    elif fv and fv[0] == "<Null>":
                        values.append("")
                    elif fv:
                        values.append(_number(fv[0]) if numeric else fv[0])
                if not values:
                    continue
                cats.append(QgsRendererCategory(values[0] if len(values) == 1 else values, self.symbol(c.get("symbol"), geometry),
                                                str(c.get("label") or values[0]), c.get("visible", True) is not False))
        if r.get("defaultSymbol") and (r.get("useDefaultSymbol") or not cats):
            if not cats:
                return QgsSingleSymbolRenderer(self.symbol(r["defaultSymbol"], geometry))
            cats.append(QgsRendererCategory("", self.symbol(r["defaultSymbol"], geometry), str(r.get("defaultLabel") or "Otros")))
        return QgsCategorizedSymbolRenderer(attribute, cats)

    def _value(self, r, fields):
        """Campo (o cociente) que clasifica."""
        f = cim.match_field(r.get("field"), fields)
        if f is None:
            e = cim.expression((r.get("valueExpressionInfo") or {}).get("expression"), "Arcade", fields)
            if e is None:
                self.note("la clasificación usa el campo «%s», que la capa no tiene" % (r.get("field") or "?"))
            return e
        norm = cim.match_field(r.get("normalizationField"), fields) if r.get("normalizationField") else None
        if norm:
            return '"%s" / nullif("%s", 0)' % (f, norm)
        if r.get("normalizationType") == "Percent":
            return '100.0 * "%s" / sum("%s")' % (f, f)
        return f

    def _breaks(self, r, geometry, fields):
        value = self._value(r, fields)
        if value is None:
            return None
        if r.get("classBreakType") == "UnclassedColor":
            return self._unclassed(r, value, geometry)
        out, low = [], _num(r, "minimumBreak", -math.inf)
        for b in cim.items(r.get("breaks")):
            up = _num(b, "upperBound")
            if math.isinf(low):
                low = min(up, 0.0)
            # el constructor con QgsClassificationRange truena en QGIS 3.28: el de (mínimo, máximo, símbolo, etiqueta) sirve en todas
            out.append(QgsRendererRange(low, up, self.symbol(b.get("symbol"), geometry),
                                        str(b.get("label") or "%g – %g" % (low, up))))
            low = up
        if not out:
            return None
        return QgsGraduatedSymbolRenderer(value, out)

    def _unclassed(self, r, value, geometry):
        for v in cim.items(r.get("visualVariables")):
            if cim.kind_of(v) == "CIMColorVisualVariable":
                stops = cim.ramp(v.get("colorRamp") or {})
                low, high = _num(v, "minValue"), _num(v, "maxValue")
                if len(stops) > 1 and high > low:
                    first = cim.items(r.get("breaks"))
                    sym = self.symbol((first[0] if first else {}).get("symbol") or r.get("defaultSymbol"), geometry)
                    ranges, n = [], 10
                    ramp = _gradient(stops)
                    for i in range(n):
                        a, b = low + (high - low) * i / n, low + (high - low) * (i + 1) / n
                        s = sym.clone()
                        s.setColor(ramp.color((i + 0.5) / n))
                        ranges.append(QgsRendererRange(a, b, s, "%g – %g" % (a, b)))
                    out = QgsGraduatedSymbolRenderer(value, ranges)
                    self.note("colores sin clases (los dejé en 10 clases)")
                    return out
        self.note("la clasificación sin clases")
        return None

    def _proportional(self, r, geometry, fields):
        value = self._value(r, fields)
        if value is None:
            return None
        sym = self.symbol(r.get("minimumSymbol") or r.get("symbol") or r.get("defaultSymbol"), geometry)
        low, high = _num(r, "minDataValue", 1.0), _num(r, "maxDataValue", 100.0)
        if geometry == QgsWkbTypes.PointGeometry and high > low:
            q = value if " " in value or "(" in value else '"%s"' % value
            base = sym.size()
            sym.setDataDefinedSize(QgsProperty.fromExpression("scale_exp(%s, %r, %r, %r, %r, 0.57)" % (
                q, low, high, base, base * min(12.0, (high / low) ** 0.57 if low > 0 else 8.0))))
        else:
            self.note("los tamaños proporcionales")
        return QgsSingleSymbolRenderer(sym)

    def _rotate(self, renderer, r, fields):
        if renderer is None:
            return None
        for v in cim.items(r.get("visualVariables")):
            if cim.kind_of(v) == "CIMRotationVisualVariable":
                info = v.get("visualVariableInfoZ") or {}
                f = cim.match_field(str(info.get("expression") or "").replace("$feature.", ""), fields) or \
                    cim.match_field((info.get("valueExpressionInfo") or {}).get("expression", "").replace("$feature.", ""), fields)
                if f:
                    _turn(renderer, '"%s"' % f if v.get("rotationTypeZ") == "Geographic" else '90 - "%s"' % f)
        return renderer

    # ---------------------------------------------------------------- etiquetas
    def labels(self, d, layer):
        classes = [c for c in cim.items(d.get("labelClasses")) if c.get("visibility", True) is not False]
        fields = [f.name() for f in layer.fields()]
        ready = []
        for c in classes:
            text = c.get("expression")
            e = cim.expression(text, c.get("expressionEngine"), fields)
            if e is None:
                f = cim.one_field(text, fields)
                if f is None:
                    self.note("una etiqueta con código («%s»)" % str(text or "")[:40])
                    continue
                self.note("una etiqueta con código (dejé sólo el campo «%s»)" % f)
                e = '"%s"' % f
            ready.append((c, self._label(c, e, layer.geometryType())))
        if not ready:
            return None
        if len(ready) == 1 and not ready[0][0].get("whereClause"):
            return QgsVectorLayerSimpleLabeling(ready[0][1])
        root = QgsRuleBasedLabeling.Rule(None)
        for c, s in ready:
            rule = QgsRuleBasedLabeling.Rule(s, 0, 0, str(c.get("whereClause") or ""), str(c.get("name") or ""))
            root.appendChild(rule)
        return QgsRuleBasedLabeling(root)

    def _label(self, c, e, geometry):
        s = QgsPalLayerSettings()
        simple = e.startswith('"') and e.endswith('"') and e.count('"') == 2
        s.fieldName, s.isExpression = (e.strip('"'), False) if simple else (e, True)
        t = _symbol_of(c.get("textSymbol"))
        fmt = QgsTextFormat()
        style = str(t.get("fontStyleName") or "Regular")
        font = QFont(str(t.get("fontFamilyName") or "Arial"))
        font.setBold("bold" in style.lower())
        font.setItalic("italic" in style.lower() or "oblique" in style.lower())
        fmt.setFont(font)
        fmt.setSize(_num(t, "height", 10.0))
        fmt.setSizeUnit(PT)
        for l in _layers(t.get("symbol")):
            if cim.kind_of(l) == "CIMSolidFill":
                fmt.setColor(qcolor(l.get("color")))
        halo = _num(t, "haloSize")
        if halo and t.get("haloSymbol"):
            b = QgsTextBufferSettings()
            b.setEnabled(True)
            b.setSize(halo)
            b.setSizeUnit(PT)
            for l in _layers(t.get("haloSymbol")):
                if cim.kind_of(l) == "CIMSolidFill":
                    b.setColor(qcolor(l.get("color")))
            fmt.setBuffer(b)
        s.setFormat(fmt)
        P = getattr(QgsPalLayerSettings, "Placement", QgsPalLayerSettings)
        s.placement = {QgsWkbTypes.LineGeometry: P.Line, QgsWkbTypes.PointGeometry: P.AroundPoint}.get(geometry, P.Horizontal)
        low, high = _num(c, "minimumScale"), _num(c, "maximumScale")
        if low or high:
            s.scaleVisibility = True
            s.minimumScale, s.maximumScale = low, high
        return s

    # ---------------------------------------------------------------- ráster
    def raster(self, d, layer):
        c = d.get("colorizer") or {}
        kind, provider = cim.kind_of(c), layer.dataProvider()
        if kind == "CIMRasterRGBColorizer":
            n = layer.bandCount()
            # ArcGIS cuenta las bandas desde 0.
            bands = [min(n, int(_num(c, k, i)) + 1) for i, k in enumerate(("redBandIndex", "greenBandIndex", "blueBandIndex"))]
            if n < 3:
                return None
            from qgis.core import QgsContrastEnhancement, QgsRasterMinMaxOrigin
            out = QgsMultiBandColorRenderer(provider, *bands)
            layer.setRenderer(out)
            algo = getattr(QgsContrastEnhancement, "ContrastEnhancementAlgorithm", QgsContrastEnhancement).StretchToMinimumMaximum
            limits = getattr(QgsRasterMinMaxOrigin, "Limits", QgsRasterMinMaxOrigin).CumulativeCut
            layer.setContrastEnhancement(algo, limits)
            return True
        band = max(1, int(_num(c, "bandIndex", 0)) + 1)
        if kind == "CIMRasterUniqueValueColorizer":
            classes = []
            for g in cim.items(c.get("groups")):
                for k in cim.items(g.get("classes")):
                    for v in cim.items(k.get("values")):
                        n = _number(v)
                        if isinstance(n, (int, float)):
                            classes.append(QgsPalettedRasterRenderer.Class(n, QColor(*cim.color(k.get("color"))), str(k.get("label") or v)))
            if classes:
                return QgsPalettedRasterRenderer(provider, band, classes)
        if kind == "CIMRasterColorMapColorizer":
            cols, vals, labs = (cim.items(c.get(k)) for k in ("colors", "values", "labels"))
            classes = [QgsPalettedRasterRenderer.Class(_number(v), QColor(*cim.color(col)), str(labs[i]) if i < len(labs) else str(v))
                       for i, (v, col) in enumerate(zip(vals, cols))]
            if classes:
                return QgsPalettedRasterRenderer(provider, band, classes)
        T = getattr(QgsColorRampShader, "Type", QgsColorRampShader)
        if kind == "CIMRasterClassifyColorizer":
            found = [QgsColorRampShader.ColorRampItem(_num(b, "upperBound"), QColor(*cim.color(b.get("color"))), str(b.get("label") or ""))
                     for b in cim.items(c.get("classBreaks"))]
            if found:
                return self._shader(provider, band, found, T.Discrete)
        if kind == "CIMRasterStretchColorizer":
            stops = cim.ramp(c.get("colorRamp") or {})
            stats = c.get("stretchStats") or {}
            low, high = _num(stats, "min"), _num(stats, "max")
            if high <= low:
                from qgis.core import QgsRasterBandStats
                sc = getattr(QgsRasterBandStats, "Stats", QgsRasterBandStats)
                st = provider.bandStatistics(band, getattr(sc, "Min", None) | getattr(sc, "Max", None))
                low, high = st.minimumValue, st.maximumValue
            if len(stops) > 1 and high > low:
                if c.get("invert"):
                    stops = [(1 - p, col) for p, col in reversed(stops)]
                found = [QgsColorRampShader.ColorRampItem(low + (high - low) * p, QColor(*col), "%g" % (low + (high - low) * p))
                         for p, col in stops]
                return self._shader(provider, band, found, T.Interpolated)
        self.note("los colores del ráster")
        return None

    @staticmethod
    def _shader(provider, band, found, how):
        fn = QgsColorRampShader()
        fn.setColorRampType(how)
        fn.setColorRampItemList(found)
        fn.setMinimumValue(found[0].value)
        fn.setMaximumValue(found[-1].value)
        shader = QgsRasterShader()
        shader.setRasterShaderFunction(fn)
        out = QgsSingleBandPseudoColorRenderer(provider, band, shader)
        out.setClassificationMin(found[0].value)
        out.setClassificationMax(found[-1].value)
        return out


def _turn(renderer, expression):
    """Gira los marcadores según un campo. Las listas de clases se guardan: en QGIS 4 soltarlas cierra el programa."""
    if isinstance(renderer, QgsCategorizedSymbolRenderer):
        parts, put = renderer.categories(), renderer.updateCategorySymbol
    elif isinstance(renderer, QgsGraduatedSymbolRenderer):
        parts, put = renderer.ranges(), renderer.updateRangeSymbol
    else:
        parts, put = [renderer], lambda _i, s: renderer.setSymbol(s)
    for i, part in enumerate(parts):
        s = part.symbol().clone()
        if isinstance(s, QgsMarkerSymbol):
            s.setDataDefinedAngle(QgsProperty.fromExpression(expression))
            put(i, s)


def _number(text):
    try:
        v = float(str(text).replace(",", ""))
        return int(v) if v.is_integer() else v
    except ValueError:
        return text


def _gradient(stops):
    first, last = QColor(*stops[0][1]), QColor(*stops[-1][1])
    return QgsGradientColorRamp(first, last, False, [QgsGradientStop(p, QColor(*c)) for p, c in stops[1:-1] if 0 < p < 1])


# ------------------------------------------------------------------ geometría de Esri → trazo SVG (la y va hacia abajo)
def _svg_path(geom):
    out = []
    for key, close in (("rings", True), ("curveRings", True), ("paths", False), ("curvePaths", False)):
        for part in cim.items(geom.get(key)):
            prev = None
            for p in part:
                if isinstance(p, dict):
                    if prev is None:
                        continue
                    piece, prev = _curve(prev, p)
                    out.append(piece)
                    continue
                out.append("%s%.4f %.4f" % ("M" if prev is None else "L", p[0], -p[1]))
                prev = p
            if close and prev is not None:
                out.append("Z")
    if not out and geom.get("xmin") is not None:
        a, b, c, d = (geom[k] for k in ("xmin", "ymin", "xmax", "ymax"))
        out = ["M%.4f %.4fL%.4f %.4fL%.4f %.4fL%.4f %.4fZ" % (a, -b, c, -b, c, -d, a, -d)]
    return "".join(out)


def _curve(prev, seg):
    if "b" in seg:                                  # Bézier: [fin, control 1, control 2]
        end, c1, c2 = seg["b"][:3]
        return "C%.4f %.4f %.4f %.4f %.4f %.4f" % (c1[0], -c1[1], c2[0], -c2[1], end[0], -end[1]), end
    if "a" in seg:                                  # arco o elipse: [fin, centro, menor, horario, giro, eje, razón]
        a = seg["a"]
        end, center = a[0], a[1]
        minor, clockwise = bool(a[2]) if len(a) > 2 else False, bool(a[3]) if len(a) > 3 else False
        rot = a[4] if len(a) > 4 else 0.0
        rx = a[5] if len(a) > 5 else math.hypot(prev[0] - center[0], prev[1] - center[1])
        ry = rx * (a[6] if len(a) > 6 else 1.0)
        sweep = 1 if clockwise else 0               # con la y invertida, horario se ve horario en SVG (sweep = 1)
        turn = -math.degrees(rot)
        if math.hypot(prev[0] - end[0], prev[1] - end[1]) < 1e-9:       # vuelta completa: dos medias
            mid = (2 * center[0] - prev[0], 2 * center[1] - prev[1])
            half = "A%.4f %.4f %.3f 0 %d %.4f %.4f"
            return half % (rx, ry, turn, sweep, mid[0], -mid[1]) + half % (rx, ry, turn, sweep, end[0], -end[1]), end
        return "A%.4f %.4f %.3f %d %d %.4f %.4f" % (rx, ry, turn, 0 if minor else 1, sweep, end[0], -end[1]), end
    if "c" in seg:                                  # arco por tres puntos: [fin, punto intermedio]
        end, mid = seg["c"][:2]
        (x1, y1), (x2, y2), (x3, y3) = prev[:2], mid[:2], end[:2]
        det = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
        if abs(det) < 1e-9:
            return "L%.4f %.4f" % (end[0], -end[1]), end
        ux = ((x1 ** 2 + y1 ** 2) * (y2 - y3) + (x2 ** 2 + y2 ** 2) * (y3 - y1) + (x3 ** 2 + y3 ** 2) * (y1 - y2)) / det
        uy = ((x1 ** 2 + y1 ** 2) * (x3 - x2) + (x2 ** 2 + y2 ** 2) * (x1 - x3) + (x3 ** 2 + y3 ** 2) * (x2 - x1)) / det
        r = math.hypot(x1 - ux, y1 - uy)
        clockwise = (x2 - x1) * (y3 - y1) - (y2 - y1) * (x3 - x1) < 0
        # Arco largo si el centro queda del mismo lado que el punto intermedio respecto a la cuerda.
        side = lambda x, y: (x3 - x1) * (y - y1) - (y3 - y1) * (x - x1)  # noqa: E731
        large = side(ux, uy) * side(x2, y2) > 0
        return "A%.4f %.4f 0 %d %d %.4f %.4f" % (r, r, int(large), int(clockwise), end[0], -end[1]), end
    return "", prev


# ------------------------------------------------------------------ aplicar a una capa
def geometry_of(d):
    """Geometría que espera la simbología de una definición: "point" | "line" | "polygon" | "raster" | None."""
    if d.get("colorizer"):
        return "raster"
    seen = set()

    def walk(o):
        if isinstance(o, dict):
            t = o.get("type")
            if t in ("CIMPointSymbol", "CIMLineSymbol", "CIMPolygonSymbol"):
                seen.add(t)
                return
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk({k: v for k, v in (d.get("renderer") or {}).items() if k != "visualVariables"})
    for t, name in (("CIMPointSymbol", "point"), ("CIMLineSymbol", "line"), ("CIMPolygonSymbol", "polygon")):
        if seen == {t}:
            return name
    return None


def apply_style(layer, d, labels=True):
    """Pone la simbología de la definición CIM en la capa → [lo que no se pudo pasar]."""
    from qgis.core import QgsRasterLayer
    conv = Converter()
    if isinstance(layer, QgsRasterLayer):
        r = conv.raster(d, layer)
        if r is not None and r is not True:
            layer.setRenderer(r)
        if _num(d, "transparency"):
            layer.renderer().setOpacity(1 - _num(d, "transparency") / 100)
    elif layer.isSpatial():
        r = conv.renderer(d.get("renderer") or {}, layer)
        if r is not None:
            layer.setRenderer(r)
        if labels and d.get("labelVisibility"):
            lab = conv.labels(d, layer)
            if lab is not None:
                layer.setLabeling(lab)
                layer.setLabelsEnabled(True)
        if _num(d, "transparency"):
            layer.setOpacity(1 - _num(d, "transparency") / 100)
    low, high = _num(d, "minScale"), _num(d, "maxScale")
    if low or high:
        layer.setScaleBasedVisibility(True)
        layer.setMinimumScale(low)
        layer.setMaximumScale(high)
    layer.triggerRepaint()
    return conv.notes
