"""Simbología y etiquetas: símbolo único, categorizado, graduado, etiquetas, opacidad y ráster."""

import re

from qgis.core import (
    QgsGradientColorRamp,
    QgsGradientStop,
    QgsCategorizedSymbolRenderer,
    QgsGraduatedSymbolRenderer,
    QgsLineSymbol,
    QgsPalLayerSettings,
    QgsRasterLayer,
    QgsSingleSymbolRenderer,
    QgsStyle,
    QgsSymbol,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorLayerSimpleLabeling,
)
from qgis.PyQt.QtGui import QColor, QFont

from ..core.text import normalize, parse_color, rank_candidates
from .registry import RISK_EDIT, RISK_READ, Param, ToolError

DEFAULT_RAMP = "Spectral"
_METHODS = ("cuantiles", "jenks", "intervalos iguales", "bonitos", "desviacion estandar")


# Colores de altitud (verde → ocre → café → blanco): QGIS no trae una rampa así en su lista de siempre.
_TERRAIN = "#2e7d4f,#8fbf6a,#e9e2a0,#d1a45c,#9a6538,#c9b8ab,#ffffff"


def _ramp(name):
    if normalize(name or "") in ("terreno", "terrain", "altitud", "hipsometrica"):
        colors = _TERRAIN.split(",")
        stops = [QgsGradientStop(i / (len(colors) - 1), QColor(c)) for i, c in enumerate(colors)][1:-1]
        return QgsGradientColorRamp(QColor(colors[0]), QColor(colors[-1]), False, stops), "terreno"
    style = QgsStyle.defaultStyle()
    names = style.colorRampNames()
    if not name:
        name = DEFAULT_RAMP
    for n in names:
        if normalize(n) == normalize(name):
            return style.colorRamp(n), n
    ranked = rank_candidates(name, names, threshold=0.6, limit=1)
    if ranked:
        return style.colorRamp(ranked[0][0]), ranked[0][0]
    raise ToolError("No existe la rampa '%s'. Algunas: %s" % (name, ", ".join(names[:25])))


def _fmt_num(v):
    v = float(v)
    if abs(v) >= 100 or v == int(v):
        return "{:,.0f}".format(v)
    return "{:,.2f}".format(v)


def _qualitative(count, soft=True):
    """Rampa de colores bien distintos: cualitativa de QGIS si existe; si no, aleatoria suave."""
    style = QgsStyle.defaultStyle()
    names = style.colorRampNames()
    for name in (("Pastel1", "Set3", "Pastel2") if soft and count <= 9 else ("Set3", "Paired", "Set2")):
        if name in names:
            return style.colorRamp(name), name
    from qgis.core import QgsLimitedRandomColorRamp
    if soft:
        return QgsLimitedRandomColorRamp(max(count, 1), 0, 359, 35, 80, 210, 245), "pastel aleatoria"
    return QgsLimitedRandomColorRamp(max(count, 1), 0, 359, 60, 160, 170, 240), "aleatoria"


def _color(value, what="color"):
    c = parse_color(value)
    if not c:
        raise ToolError("No reconozco el %s '%s'. Usa un nombre (rojo, verde…) o #rrggbb." % (what, value))
    return QColor(c)


def _classification(method):
    from qgis.core import (
        QgsClassificationEqualInterval,
        QgsClassificationJenks,
        QgsClassificationPrettyBreaks,
        QgsClassificationQuantile,
        QgsClassificationStandardDeviation,
    )
    m = normalize(method or "cuantiles")
    if "jenks" in m or "natural" in m:
        return QgsClassificationJenks()
    if "igual" in m or "equal" in m:
        return QgsClassificationEqualInterval()
    if "bonit" in m or "pretty" in m or "redond" in m:
        return QgsClassificationPrettyBreaks()
    if "desv" in m or "std" in m:
        return QgsClassificationStandardDeviation()
    return QgsClassificationQuantile()


def _apply_symbol_props(symbol, geometry_type, fill=None, stroke=None, stroke_width=None, size=None):
    if fill:
        symbol.setColor(_color(fill))
    for i in range(symbol.symbolLayerCount()):
        sl = symbol.symbolLayer(i)
        if stroke and isinstance(symbol, QgsLineSymbol):      # en una línea, el «borde» es la línea misma
            sl.setColor(_color(stroke, "color de línea"))
        elif stroke and hasattr(sl, "setStrokeColor"):
            sl.setStrokeColor(_color(stroke, "color de borde"))
        if stroke_width is not None:
            if hasattr(sl, "setStrokeWidth"):
                sl.setStrokeWidth(float(stroke_width))
            elif hasattr(sl, "setWidth"):
                sl.setWidth(float(stroke_width))
    if size is not None:
        if hasattr(symbol, "setSize"):
            symbol.setSize(float(size))
        elif hasattr(symbol, "setWidth"):
            symbol.setWidth(float(size))


def register(qtools):
    reg = qtools.registry

    def remember(lyr):
        prev = lyr.renderer().clone() if lyr.renderer() else None
        qtools._push_undo("estilo de '%s'" % lyr.name(),
                          lambda: (lyr.setRenderer(prev.clone()) if prev else None, qtools._refresh(lyr)))

    @reg.tool("set_layer_style",
              "Estilo de símbolo único para TODA la capa: relleno, borde, grosor del borde (mm), tamaño de punto/"
              "ancho de línea (mm) y opacidad. Sólo cambia lo que indiques.",
              [Param("layer", "string", "capa vectorial"),
               Param("fill_color", "string", "color de relleno", required=False),
               Param("stroke_color", "string", "color de borde/contorno", required=False),
               Param("stroke_width", "number", "grosor del borde en mm", required=False),
               Param("size", "number", "tamaño de punto o ancho de línea en mm", required=False),
               Param("opacity", "number", "0 a 1", required=False)], risk=RISK_EDIT)
    def set_layer_style(layer, fill_color=None, stroke_color=None, stroke_width=None, size=None, opacity=None):
        lyr = qtools.resolve_layer(layer, vector=True)
        remember(lyr)
        renderer = lyr.renderer()
        if isinstance(renderer, QgsSingleSymbolRenderer):
            symbol = renderer.symbol().clone()
        else:
            symbol = QgsSymbol.defaultSymbol(lyr.geometryType())
        _apply_symbol_props(symbol, lyr.geometryType(), fill_color, stroke_color, stroke_width, size)
        lyr.setRenderer(QgsSingleSymbolRenderer(symbol))
        if opacity is not None:
            lyr.setOpacity(max(0.0, min(1.0, float(opacity))))
        qtools._refresh(lyr)
        return {"message": "Estilo actualizado en '%s'." % lyr.name()}

    @reg.tool("set_categorized_style",
              "Simbología categorizada: un color por cada valor distinto de un campo (p. ej. por estado o tipo).",
              [Param("layer", "string", "capa vectorial"),
               Param("field", "string", "campo"),
               Param("ramp", "string", "rampa de color (Spectral, Viridis, Set1, Pastel1, Random…)", required=False),
               Param("stroke_color", "string", "color de borde", required=False)], risk=RISK_EDIT)
    def set_categorized_style(layer, field, ramp=None, stroke_color=None):
        lyr, note = qtools.layer_with_field(qtools.resolve_layer(layer, vector=True), field)
        field = qtools._field(lyr, field)
        idx = lyr.fields().indexOf(field)
        values = sorted(lyr.uniqueValues(idx), key=lambda v: str(v))
        if not values:
            raise ToolError("El campo '%s' no tiene valores en '%s'." % (field, lyr.name()))
        if len(values) > 300:
            raise ToolError("El campo tiene %d valores distintos; demasiados para categorizar. "
                            "Usa set_graduated_style si es numérico." % len(values))
        base = QgsSymbol.defaultSymbol(lyr.geometryType())
        if stroke_color:
            _apply_symbol_props(base, lyr.geometryType(), stroke=stroke_color)
        cats = QgsCategorizedSymbolRenderer.createCategories(values, base, lyr, field)
        renderer = QgsCategorizedSymbolRenderer(field, cats)
        if ramp:
            color_ramp, ramp_name = _ramp(ramp)
        else:  # rampa cualitativa: colores bien distintos (nada de 239 tonos de azul)
            color_ramp, ramp_name = _qualitative(len(values), soft=len(values) <= 12)
        renderer.updateColorRamp(color_ramp)
        remember(lyr)
        lyr.setRenderer(renderer)
        qtools._refresh(lyr)
        return {"message": "Categoricé '%s' por %s: %d categorías (rampa %s)." % (lyr.name(), field, len(values), ramp_name)
                + (" " + note if note else "")}

    @reg.tool("set_graduated_style",
              "Simbología graduada para un campo numérico (coropletas): clases y método de clasificación.",
              [Param("layer", "string", "capa vectorial"),
               Param("field", "string", "campo numérico o expresión"),
               Param("classes", "integer", "número de clases", required=False, default=5),
               Param("method", "string", "cuantiles | jenks | intervalos iguales | bonitos | desviacion estandar",
                     required=False, default="cuantiles"),
               Param("ramp", "string", "rampa de color (Viridis, Reds, Blues, YlOrRd, RdYlGn…)", required=False)],
              risk=RISK_EDIT)
    def set_graduated_style(layer, field, classes=5, method="cuantiles", ramp=None):
        lyr, note = qtools.layer_with_field(qtools.resolve_layer(layer, vector=True), field)
        if normalize(field) in [normalize(n) for n in lyr.fields().names()]:
            field = qtools._field(lyr, field)
            if not lyr.fields().field(field).isNumeric():
                raise ToolError("El campo '%s' no es numérico; usa set_categorized_style." % field)
        renderer = QgsGraduatedSymbolRenderer(field)
        renderer.setSourceSymbol(QgsSymbol.defaultSymbol(lyr.geometryType()))
        color_ramp, ramp_name = _ramp(ramp or "Viridis")
        renderer.setSourceColorRamp(color_ramp)
        renderer.setClassificationMethod(_classification(method))
        renderer.updateClasses(lyr, max(2, min(int(classes or 5), 12)))
        if not renderer.ranges():
            raise ToolError("No se pudieron calcular clases para '%s'." % field)
        made = len(renderer.ranges())       # desde setRenderer es de la capa: QGIS puede cambiarlo por otro y borrarlo
        remember(lyr)
        lyr.setRenderer(renderer)
        qtools._refresh(lyr)
        return {"message": ("Graduado '%s' por %s: %d clases (%s, rampa %s)."
                            % (lyr.name(), field, made, method, ramp_name))
                + (" " + note if note else "")}

    @reg.tool("set_labels",
              "Activa o desactiva etiquetas de una capa con un campo o expresión.",
              [Param("layer", "string", "capa vectorial"),
               Param("field", "string", "campo o expresión a mostrar", required=False),
               Param("enabled", "boolean", "false para quitar etiquetas", required=False, default=True),
               Param("size", "number", "tamaño de letra en puntos", required=False, default=9),
               Param("color", "string", "color del texto", required=False, default="negro"),
               Param("buffer", "boolean", "halo blanco alrededor del texto", required=False, default=True),
               Param("bold", "boolean", "negrita", required=False, default=False)], risk=RISK_EDIT)
    def set_labels(layer, field=None, enabled=True, size=9, color="negro", buffer=True, bold=False):
        lyr = qtools.resolve_layer(layer, vector=True)
        prev_labeling = lyr.labeling().clone() if lyr.labeling() else None
        prev_enabled = lyr.labelsEnabled()

        def undo():
            lyr.setLabeling(prev_labeling.clone() if prev_labeling else None)
            lyr.setLabelsEnabled(prev_enabled)
            lyr.triggerRepaint()

        if not enabled:
            lyr.setLabelsEnabled(False)
            lyr.triggerRepaint()
            qtools._push_undo("etiquetas de '%s'" % lyr.name(), undo)
            return {"message": "Etiquetas desactivadas en '%s'." % lyr.name()}
        if not field and prev_enabled and prev_labeling is not None and hasattr(prev_labeling, "settings"):
            old = prev_labeling.settings()      # sólo cambia el estilo: se queda el mismo campo
            field = old.fieldName
        if not field:   # sin campo ni etiquetas previas: el de nombre, si hay uno claro
            noms = [f.name() for f in lyr.fields() if normalize(f.name()).startswith(("nom", "name"))]
            field = noms[0] if len(noms) == 1 else None
        if not field:
            raise ToolError("Indica el campo a etiquetar. Campos: %s" % ", ".join(lyr.fields().names()[:30]))
        settings = QgsPalLayerSettings()
        names = lyr.fields().names()
        if normalize(field) in [normalize(n) for n in names]:
            settings.fieldName = qtools._field(lyr, field)
            settings.isExpression = False
        elif re.fullmatch(r"[^\W\d]\w*", field):      # una palabra sola: un campo dicho a medias («elevación»)
            settings.fieldName = qtools._field(lyr, field)   # → ELEV, o error con la lista de campos
            settings.isExpression = False
        else:
            settings.fieldName = field
            settings.isExpression = True
        fmt = QgsTextFormat()
        font = QFont()
        font.setBold(bool(bold))
        fmt.setFont(font)
        fmt.setSize(float(size or 9))
        fmt.setColor(_color(color or "negro"))
        if buffer:
            buf = QgsTextBufferSettings()
            buf.setEnabled(True)
            buf.setSize(0.8)
            buf.setColor(QColor("white"))
            fmt.setBuffer(buf)
        settings.setFormat(fmt)
        lyr.setLabeling(QgsVectorLayerSimpleLabeling(settings))
        lyr.setLabelsEnabled(True)
        lyr.triggerRepaint()
        qtools._push_undo("etiquetas de '%s'" % lyr.name(), undo)
        return {"message": "Etiquetas de '%s' con %s." % (lyr.name(), settings.fieldName)}

    @reg.tool("set_layer_opacity", "Cambia la opacidad (transparencia) de cualquier capa, vectorial o ráster.",
              [Param("layer", "string", "capa"), Param("opacity", "number", "0 transparente a 1 opaca")],
              risk=RISK_EDIT)
    def set_layer_opacity(layer, opacity):
        lyr = qtools.resolve_layer(layer)
        prev = lyr.opacity() if hasattr(lyr, "opacity") else None
        value = max(0.0, min(1.0, float(opacity if opacity <= 1 else opacity / 100.0)))
        if isinstance(lyr, QgsRasterLayer):
            prev = lyr.renderer().opacity()
            lyr.renderer().setOpacity(value)
            qtools._push_undo("opacidad de '%s'" % lyr.name(),
                              lambda: (lyr.renderer().setOpacity(prev), lyr.triggerRepaint()))
        else:
            lyr.setOpacity(value)
            qtools._push_undo("opacidad de '%s'" % lyr.name(),
                              lambda: (lyr.setOpacity(prev), lyr.triggerRepaint()))
        lyr.triggerRepaint()
        return {"message": "Opacidad de '%s': %d%%." % (lyr.name(), round(value * 100))}

    def _discrete_raster(layer, ramp, band, classes, breaks, method):
        """Ráster en clases discretas: límites dados o intervalos iguales/cuantiles; la última clase abierta."""
        import math as _m
        from qgis.core import (QgsColorRampShader, QgsRasterBandStats, QgsRasterShader,
                               QgsSingleBandPseudoColorRenderer)
        lyr = qtools.resolve_layer(layer)
        if not isinstance(lyr, QgsRasterLayer):
            raise ToolError("'%s' no es un ráster." % lyr.name())
        band = int(band or 1)
        try:
            from qgis.core import Qgis
            all_stats = Qgis.RasterBandStatistic.All
        except AttributeError:
            all_stats = QgsRasterBandStats.All
        st = lyr.dataProvider().bandStatistics(band, all_stats)
        lo, hi = st.minimumValue, st.maximumValue
        if isinstance(breaks, str):
            breaks = [b for b in re.split(r"[,;\s]+", breaks) if b]
        if breaks:
            limits = sorted(float(str(b).replace(",", ".")) for b in breaks)
            limits = [b for b in limits if b < hi] or limits[:1]
        else:
            n = max(2, min(int(classes or 5), 20))
            if normalize(str(method or "")).startswith("cuant"):
                limits = _quantile_limits(lyr, band, n)
            else:
                step = (hi - lo) / n
                limits = [lo + step * i for i in range(1, n)]
        color_ramp, ramp_name = _ramp(ramp or "Spectral")
        n_cls = len(limits) + 1
        items = []
        prev = lo
        for i, up in enumerate(limits + [_m.inf]):
            col = color_ramp.color(i / max(1, n_cls - 1))
            if up == _m.inf:
                label = "> %s" % _fmt_num(prev)
                value = hi if hi > prev else prev + 1e-9
                item = QgsColorRampShader.ColorRampItem(_m.inf, col, label)
            else:
                label = ("≤ %s" % _fmt_num(up)) if i == 0 else ("%s – %s" % (_fmt_num(prev), _fmt_num(up)))
                item = QgsColorRampShader.ColorRampItem(up, col, label)
            items.append(item)
            prev = up
        fn = QgsColorRampShader(lo, hi)
        kind = getattr(QgsColorRampShader, "Discrete", None) or QgsColorRampShader.Type.Discrete
        fn.setColorRampType(kind)
        fn.setColorRampItemList(items)
        sh = QgsRasterShader()
        sh.setRasterShaderFunction(fn)
        prev_r = lyr.renderer().clone()
        r = QgsSingleBandPseudoColorRenderer(lyr.dataProvider(), band, sh)
        try:
            r.setClassificationMin(lo)
            r.setClassificationMax(hi)
        except Exception:  # noqa: BLE001
            pass
        lyr.setRenderer(r)
        lyr.triggerRepaint()
        qtools._push_undo("estilo de '%s'" % lyr.name(),
                          lambda: (lyr.setRenderer(prev_r.clone()), lyr.triggerRepaint()))
        qtools._refresh(lyr)
        return {"message": "Ráster '%s' en %d clases discretas (%s; rampa %s): %s. Valores de %s a %s." % (
            lyr.name(), n_cls, "límites dados" if breaks else method, ramp_name,
            "; ".join(i.label for i in items), _fmt_num(lo), _fmt_num(hi))}

    def _quantile_limits(lyr, band, n):
        from osgeo import gdal
        import numpy as np
        ds = gdal.Open(lyr.source().split("|")[0])
        b = ds.GetRasterBand(band)
        a = b.ReadAsArray().astype("float64")
        nd = b.GetNoDataValue()
        a = a[np.isfinite(a)] if nd is None else a[(a != nd) & np.isfinite(a)]
        return sorted(set(float(np.percentile(a, 100.0 * i / n)) for i in range(1, n)))

    @reg.tool("set_raster_style",
              "Estilo de un ráster de una banda (DEM, NDVI…) con una rampa de color, o en escala de grises.",
              [Param("layer", "string", "capa ráster"),
               Param("ramp", "string", "rampa (Spectral, Viridis, RdYlGn, Greys…)", required=False),
               Param("band", "integer", "banda", required=False, default=1),
               Param("classes", "integer", "clases de color", required=False, default=8),
               Param("mode", "string", "continuo | discreto (clases con límites, como un mapa de intervalos)",
                     required=False, default="continuo"),
               Param("breaks", "array", "límites de clase (discreto), p. ej. [10, 20, 30]; la última clase queda "
                     "abierta hasta el máximo", required=False),
               Param("method", "string", "intervalo igual | cuantiles (discreto sin breaks)", required=False,
                     default="intervalo igual")], risk=RISK_EDIT,
              aliases={"rampa": "ramp", "clases": "classes", "modo": "mode", "limites": "breaks", "cortes": "breaks",
                       "metodo": "method", "interval": "breaks"})
    def set_raster_style(layer, ramp=None, band=1, classes=8, mode="continuo", breaks=None, method="intervalo igual"):
        if breaks or normalize(str(mode or "")).startswith(("disc", "clas", "interv")):
            return _discrete_raster(layer, ramp, band, classes, breaks, method)
        from qgis.core import QgsColorRampShader, QgsRasterShader, QgsSingleBandPseudoColorRenderer
        lyr = qtools.resolve_layer(layer)
        if not isinstance(lyr, QgsRasterLayer):
            raise ToolError("'%s' no es un ráster." % lyr.name())
        band = int(band or 1)
        # La sobrecarga de entero está obsoleta desde QGIS 3.40. El valor por omisión solicita todas.
        stats = lyr.dataProvider().bandStatistics(band)
        color_ramp, ramp_name = _ramp(ramp or "Spectral")
        shader_fn = QgsColorRampShader(stats.minimumValue, stats.maximumValue, color_ramp)
        shader_fn.classifyColorRamp(max(2, min(int(classes or 8), 20)), band, lyr.extent(), lyr.dataProvider())
        shader = QgsRasterShader()
        shader.setRasterShaderFunction(shader_fn)
        prev = lyr.renderer().clone()
        lyr.setRenderer(QgsSingleBandPseudoColorRenderer(lyr.dataProvider(), band, shader))
        lyr.triggerRepaint()
        qtools._push_undo("estilo de '%s'" % lyr.name(), lambda: (lyr.setRenderer(prev.clone()), lyr.triggerRepaint()))
        qtools._refresh(lyr)
        return {"message": "Ráster '%s' con rampa %s (%.2f a %.2f)." % (lyr.name(), ramp_name,
                                                                       stats.minimumValue, stats.maximumValue)}

    @reg.tool("auto_style",
              "Da a una capa un estilo bonito y legible automáticamente: colores suaves, bordes finos, color por "
              "región/continente si existe ese campo y etiquetas con el nombre si no son demasiadas.",
              [Param("layer", "string", "capa vectorial (o 'capa activa')"),
               Param("labels", "boolean", "añadir etiquetas con el nombre", required=False, default=True)],
              risk=RISK_EDIT)
    def auto_style(layer, labels=True):
        lyr = qtools.resolve_layer(layer, vector=True)
        names = lyr.fields().names()
        lower = {normalize(n): n for n in names}
        group = next((lower[k] for k in ("continent", "region_un", "subregion", "region", "zona", "continente",
                                         "tipo", "nivel", "clase") if k in lower), None)
        label_field = next((lower[k] for k in ("name", "nombre", "nomgeo", "nom_ent", "nom_mun", "admin",
                                               "name_es", "nom") if k in lower), None)
        remember(lyr)
        geom = lyr.geometryType()
        gname = str(geom).lower()
        is_poly = "polygon" in gname or getattr(geom, "value", geom) == 2
        is_line = "line" in gname or getattr(geom, "value", geom) == 1
        idx = lyr.fields().indexOf(group) if group else -1
        values = sorted(lyr.uniqueValues(idx), key=str) if idx >= 0 else []
        if group and 1 < len(values) <= 15:
            base = QgsSymbol.defaultSymbol(geom)
            _apply_symbol_props(base, geom, stroke="blanco" if is_poly else None, stroke_width=0.2 if is_poly else None)
            cats = QgsCategorizedSymbolRenderer.createCategories(values, base, lyr, group)
            renderer = QgsCategorizedSymbolRenderer(group, cats)
            renderer.updateColorRamp(_qualitative(len(values))[0])
            desc = "colores suaves por %s (%d grupos)" % (group, len(values))
        else:
            symbol = QgsSymbol.defaultSymbol(geom)
            if is_poly:
                _apply_symbol_props(symbol, geom, fill="#a7d3c0", stroke="#ffffff", stroke_width=0.25)
            elif is_line:
                _apply_symbol_props(symbol, geom, fill="#2b8cbe", size=0.6)
            else:
                _apply_symbol_props(symbol, geom, fill="#0f766e", stroke="#ffffff", stroke_width=0.4, size=2.6)
            renderer = QgsSingleSymbolRenderer(symbol)
            desc = "relleno suave con bordes finos" if is_poly else "color sobrio"
        lyr.setRenderer(renderer)
        lyr.setOpacity(1.0)
        if labels and label_field and lyr.featureCount() <= 400:
            settings = QgsPalLayerSettings()
            settings.fieldName = label_field
            fmt = QgsTextFormat()
            fmt.setSize(7)
            fmt.setColor(QColor("#334155"))
            buf = QgsTextBufferSettings()
            buf.setEnabled(True)
            buf.setSize(0.7)
            buf.setColor(QColor("white"))
            fmt.setBuffer(buf)
            settings.setFormat(fmt)
            lyr.setLabeling(QgsVectorLayerSimpleLabeling(settings))
            lyr.setLabelsEnabled(True)
            desc += " y etiquetas con %s" % label_field
        qtools._refresh(lyr)
        return {"message": "Estilo aplicado a '%s': %s." % (lyr.name(), desc)}

    @reg.tool("list_color_ramps", "Lista las rampas de color disponibles.")
    def list_color_ramps():
        return {"ramps": QgsStyle.defaultStyle().colorRampNames()[:80]}

    return reg
