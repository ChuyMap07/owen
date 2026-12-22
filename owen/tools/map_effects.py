"""Efectos de los mapas con diseño (2.49.0): brillo, papel recortado, relieve suizo, costas, enfoque de un lugar, lista
de los más altos y leyenda en cuadro de los mapas bivariados.

Las ideas vienen de la cartografía que John Nelson enseña en su blog (firefly, papel recortado, relieve a la Imhof,
líneas de agua, resaltar la zona de estudio); el código, los colores y las recetas son propios y sólo usan QGIS.
Nada de esto toca las capas del proyecto: va en copias o en estilos que viven dentro del mapa.
"""

from qgis.core import (
    QgsCoordinateTransform,
    QgsFillSymbol,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsProject,
    QgsRasterLayer,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt.QtGui import QColor, QPainter

from ..core import map_style as S
from .normed_layout_tools import INSET_TAG


def _rgba(color, alpha):
    c = QColor(color)
    return "%d,%d,%d,%d" % (c.red(), c.green(), c.blue(), int(alpha))


def _mix(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor(*[int(round(x + (y - x) * t)) for x, y in ((a.red(), b.red()), (a.green(), b.green()),
                                                            (a.blue(), b.blue()))]).name()


def blend_mode(name):
    name = "CompositionMode_" + name
    return getattr(QPainter, name, None) or getattr(QPainter.CompositionMode, name)


# ------------------------------------------------------------------------------------------------- brillo
def glow_line(color, width, count, k):
    """Línea que resplandece: trazos anchos casi transparentes y un hilo claro encima."""
    sym = QgsLineSymbol.createSimple({"color": _rgba(color, 20), "width": "%g" % (width * 8 + 0.9 * k),
                                      "capstyle": "round", "joinstyle": "round"})
    steps = ((4.6, 0.45, 38), (2.4, 0.15, 90)) if count <= 20000 else ((3.0, 0.2, 60),)
    for factor, extra, alpha in steps:
        sym.appendSymbolLayer(QgsLineSymbol.createSimple({
            "color": _rgba(color, alpha), "width": "%g" % (width * factor + extra * k), "capstyle": "round",
            "joinstyle": "round"}).takeSymbolLayer(0))
    sym.appendSymbolLayer(QgsLineSymbol.createSimple({
        "color": _mix(color, "#FFFFFF", 0.55), "width": "%g" % max(width * 0.75, 0.08), "capstyle": "round",
        "joinstyle": "round"}).takeSymbolLayer(0))
    return sym


def glow_point(color, size, k):
    """Punto con halo de luz."""
    sym = QgsMarkerSymbol.createSimple({"name": "circle", "color": _rgba(color, 18), "outline_style": "no",
                                        "size": "%g" % (size * 4.2)})
    for factor, alpha, tint in ((3.0, 34, 0.0), (2.0, 80, 0.0), (1.25, 210, 0.1), (0.62, 255, 0.85)):
        sym.appendSymbolLayer(QgsMarkerSymbol.createSimple({
            "name": "circle", "color": _rgba(_mix(color, "#FFFFFF", tint), alpha), "outline_style": "no",
            "size": "%g" % (size * factor)}).takeSymbolLayer(0))
    return sym


def glow_fill(fill, edge, width, k):
    """Polígono oscuro con el borde encendido."""
    sym = QgsFillSymbol.createSimple({"color": fill, "outline_style": "no"})
    for factor, alpha in ((7.0, 22), (3.2, 60), (1.0, 235)):
        line = QgsFillSymbol.createSimple({
            "style": "no", "outline_color": _rgba(_mix(edge, "#FFFFFF", 0.4 if factor == 1.0 else 0.0), alpha),
            "outline_width": "%g" % (width * factor), "joinstyle": "round"})
        sym.appendSymbolLayer(line.takeSymbolLayer(0))
    return sym


# ------------------------------------------------------------------------------------------------- papel recortado
def paper_effect(renderer, k, inner=True):
    """Sombra que cae hacia abajo a la derecha, como una hoja recortada encima de otra."""
    from qgis.core import QgsDrawSourceEffect, QgsDropShadowEffect, QgsEffectStack, QgsInnerShadowEffect
    stack = QgsEffectStack()
    drop = QgsDropShadowEffect()
    drop.setBlurLevel(2.2 * k)
    drop.setOffsetDistance(1.1 * k)
    drop.setOffsetAngle(135)
    drop.setColor(QColor("#3A2F25"))
    drop.setOpacity(0.42)
    stack.appendEffect(drop)
    stack.appendEffect(QgsDrawSourceEffect())
    if inner:
        shade = QgsInnerShadowEffect()
        shade.setBlurLevel(1.4 * k)
        shade.setOffsetDistance(0.45 * k)
        shade.setOffsetAngle(315)
        shade.setColor(QColor("#FFFFFF"))
        shade.setOpacity(0.55)
        stack.appendEffect(shade)
    stack.setEnabled(True)
    renderer.setPaintEffect(stack)


# ------------------------------------------------------------------------------------------------- colores por clase
def recolor(renderer, st, key, geometry, k, count):
    """Cambia los colores de un mapa por clases a los del estilo (la clasificación no se toca). True si aplicó."""
    from ..core import pastel
    kind = renderer.type() if renderer is not None else ""
    if kind == "graduatedSymbol":
        ranges = renderer.ranges()
        n = len(ranges)
        crosses = n > 2 and ranges[0].lowerValue() < 0 < ranges[-1].upperValue()
        colors = pastel.interpolate(st["diverging"], n) if crosses and "diverging" in st else \
            pastel.interpolate(st["ramp"], n) if "ramp" in st else pastel.ramp("pastel", n, diverging=crosses)
        for i, rng in enumerate(ranges):
            renderer.updateRangeSymbol(i, _tint(rng.symbol(), colors[i], st, geometry, k, count))
        return n > 0
    if kind == "categorizedSymbol":
        cats = renderer.categories()
        if renderer.classAttribute() == "bivariado":
            colors = [pastel.BIVARIATE.get(_biv_key(c.value())) for c in cats]
        elif len(cats) > (40 if "wada" in st else 14):
            return False
        elif "wada" in st:
            colors = S.palette_categories(st, len(cats))
        else:
            colors = pastel.categories(len(cats))
            if key == "brillo":
                bright = ("#5EEAD4", "#FFD166", "#FF7AB6", "#8AA0FF", "#9BE564", "#FF9F5A", "#C792EA", "#4CC9F0")
                colors = [bright[i % len(bright)] for i in range(len(cats))]
        for i, cat in enumerate(cats):
            if colors[i]:
                renderer.updateCategorySymbol(i, _tint(cat.symbol(), colors[i], st, geometry, k, count))
        return bool(cats)
    return False


def _tint(symbol, color, st, geometry, k, count):
    sym = symbol.clone()
    if st.get("effect") == "glow" and geometry == QgsWkbTypes.LineGeometry:
        return glow_line(color, 0.4 * k, count, k)
    if st.get("effect") == "glow" and geometry == QgsWkbTypes.PointGeometry:
        return glow_point(color, max(sym.size(), 1.4), k)
    sym.setColor(QColor(color))
    if geometry == QgsWkbTypes.PolygonGeometry:
        for i in range(sym.symbolLayerCount()):
            sl = sym.symbolLayer(i)
            if sl.layerType() == "SimpleFill":
                sl.setStrokeColor(QColor(st["border"]))
                sl.setStrokeWidth((0.12 if st.get("grid") and count <= 400 else 0.22 if count <= 400 else 0.07 if count <= 5000 else 0.02) * k)
    return sym


def _biv_key(value):
    try:
        a, b = str(value).split("-")
        return int(a), int(b)
    except ValueError:
        return None


# ------------------------------------------------------------------------------------------------- costas
def coast(layer, st, k, bounds):
    """Borde del mar: un resplandor suave o las líneas de agua de los mapas antiguos. Usa niveles de símbolo para que
    el mar de un país no tape al vecino."""
    kind = st.get("coast")
    sym = None
    passes = []
    if kind == "lineas":
        water = st["water"]
        ink = _mix(water, st["ink"], 0.42)
        for i, d in enumerate((4.6, 3.3, 2.2, 1.3, 0.6)):     # de fuera hacia la costa, cada vez más juntas
            line = _mix(water, ink, 0.45 + 0.13 * i)
            passes += [(line, 2 * d * k + 0.14 * k, 255), (water, 2 * d * k - 0.08 * k, 255)]
    elif kind == "suave":
        deep = _mix(st["water"], st.get("coast_line") or st.get("line", "#4C95BD"), 0.34)
        passes = [(deep, w * k, 24) for w in (6.2, 4.6, 3.2, 2.0, 1.0)]
    for color, width, alpha in passes:
        part = QgsFillSymbol.createSimple({"style": "no", "outline_color": _rgba(color, alpha),
                                           "outline_width": "%g" % width, "joinstyle": "round"})
        if sym is None:
            sym = part
        else:
            sym.appendSymbolLayer(part.takeSymbolLayer(0))
    land = QgsFillSymbol.createSimple({"color": st["land"], "outline_color": st["land_line"],
                                       "outline_width": "%g" % bounds, "joinstyle": "round"})
    if sym is None:
        sym = land
    else:
        sym.appendSymbolLayer(land.takeSymbolLayer(0))
        for i in range(sym.symbolLayerCount()):
            sym.symbolLayer(i).setRenderingPass(i)
        layer.renderer().setUsingSymbolLevels(True)
    layer.renderer().setSymbol(sym)


# ------------------------------------------------------------------------------------------------- relieve suizo
def _private_raster(lyr, name):
    copy = QgsRasterLayer(lyr.source(), "%s - %s" % (name, lyr.name()), lyr.providerType())
    if not copy.isValid():
        return None
    from qgis.core import QgsBilinearRasterResampler
    copy.resampleFilter().setZoomedInResampler(QgsBilinearRasterResampler())
    copy.setCustomProperty(INSET_TAG, True)
    return copy


def swiss_layers(lyr, denominator, z_factor):
    """[de arriba a abajo] bruma en los valles, sombra violeta y luz suave de varias direcciones: juntas dan el aire
    de los relieves suizos (las tintas de altura van debajo)."""
    from qgis.core import QgsColorRampShader, QgsHillshadeRenderer, QgsRasterShader, QgsSingleBandPseudoColorRenderer
    out = []
    mist = _private_raster(lyr, "Bruma")
    if mist is not None:
        provider = mist.dataProvider()
        low, high = provider.cumulativeCut(1, 0.002, 0.998, provider.extent(), 250000)[:2]
        if high > low:
            fn = QgsColorRampShader(low, high)
            from .normed_layout_tools import _enum
            fn.setColorRampType(_enum(QgsColorRampShader, "Type", "Interpolated"))
            items = []
            for t, alpha in ((0.0, 120), (0.12, 84), (0.3, 34), (0.5, 0), (1.0, 0)):
                c = QColor("#E6EEF2")
                c.setAlpha(alpha)
                items.append(QgsColorRampShader.ColorRampItem(low + (high - low) * t, c, ""))
            fn.setColorRampItemList(items)
            shader = QgsRasterShader(low, high)
            shader.setRasterShaderFunction(fn)
            mist.setRenderer(QgsSingleBandPseudoColorRenderer(provider, 1, shader))
            out.append(mist)
    for name, multi, opacity, tint in (("Sombra", False, 0.78, "#6B5F8F"), ("Luz", True, 0.55, "#8A7A68")):
        shade = _private_raster(lyr, name)
        if shade is None:
            continue
        r = QgsHillshadeRenderer(shade.dataProvider(), 1, 315, 42)
        r.setZFactor(z_factor)
        r.setMultiDirectional(multi)
        r.setOpacity(opacity)
        shade.setRenderer(r)
        shade.setBlendMode(blend_mode("Multiply"))
        hue = shade.hueSaturationFilter()
        hue.setColorizeOn(True)
        hue.setColorizeColor(QColor(tint))
        hue.setColorizeStrength(55)
        shade.brightnessFilter().setBrightness(50)
        shade.brightnessFilter().setContrast(18)
        out.append(shade)
    return out


# ------------------------------------------------------------------------------------------------- enfoque
def find_place(name, layers, world):
    """(geometría, capa, nombre) del polígono que se llama así, en las capas visibles o en el mapa del mundo."""
    from qgis.core import QgsFeatureRequest
    from ..core.text import normalize
    want = normalize(name)
    want = {"edomex": "mexico", "estado de mexico": "mexico", "cdmx": "ciudad de mexico"}.get(want, want)
    from .map_design_tools import _name_field
    for lyr in list(layers) + list(world):
        if not isinstance(lyr, QgsVectorLayer) or lyr.geometryType() != QgsWkbTypes.PolygonGeometry:
            continue
        fields = [f.name() for f in lyr.fields() if normalize(f.name()) in ("name", "name es", "name_es", "nombre")]
        first = _name_field(lyr)
        fields = [first] + [f for f in fields if f != first] if first else fields
        if not fields:
            continue
        found, shown = None, None
        request = QgsFeatureRequest()
        request.setSubsetOfAttributes(fields, lyr.fields())
        for f in lyr.getFeatures(request):
            if any(normalize(str(f[c] or "")) == want for c in fields):
                g = f.geometry()
                found = g if found is None else found.combine(g)
                shown = next(str(f[c]) for c in fields if normalize(str(f[c] or "")) == want)
        if found is not None and not found.isEmpty():
            return found, lyr, shown
    return None


def spotlight(geometry, crs, name, st, k, dark):
    """Capa privada que apaga todo lo que queda fuera del lugar y le pone un borde con luz."""
    from qgis.core import QgsFeature, QgsInvertedPolygonRenderer, QgsSingleSymbolRenderer
    lyr = QgsVectorLayer("MultiPolygon?crs=%s" % crs.authid() if crs.authid() else "MultiPolygon", "Enfoque - %s" % name,
                         "memory")
    if not crs.authid():
        lyr.setCrs(crs)
    g = geometry
    g.convertToMultiType()
    f = QgsFeature()
    f.setGeometry(g)
    lyr.dataProvider().addFeatures([f])
    lyr.updateExtents()
    lyr.setCustomProperty(INSET_TAG, True)
    veil = QgsInvertedPolygonRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"color": _rgba(st["page"], 178 if dark else 190), "outline_style": "no"})))
    lyr.setRenderer(veil)
    edge = lyr.clone()
    edge.setName("Borde - %s" % name)
    edge.setCustomProperty(INSET_TAG, True)
    sym = None
    for width, alpha in ((2.4, 28), (1.4, 60), (0.45, 255)):
        part = QgsFillSymbol.createSimple({"style": "no", "outline_color": _rgba(st["accent"], alpha),
                                           "outline_width": "%g" % (width * k), "joinstyle": "round"})
        if sym is None:
            sym = part
        else:
            sym.appendSymbolLayer(part.takeSymbolLayer(0))
    edge.setRenderer(QgsSingleSymbolRenderer(sym))
    return [edge, lyr]


# ------------------------------------------------------------------------------------------------- lista de los más altos
def top_values(lyr, limit=5):
    """[(nombre, valor, color)] de los polígonos con el valor más alto de la capa por clases; [] si no se puede."""
    from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils
    from .map_design_tools import _name_field
    r = lyr.renderer()
    field = _name_field(lyr)
    if r is None or r.type() != "graduatedSymbol" or not field or lyr.featureCount() < 6:
        return []
    attr = r.classAttribute()
    exp = None if lyr.fields().indexOf(attr) >= 0 else QgsExpression(attr)
    ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(lyr))
    rows = []
    for f in lyr.getFeatures():
        if exp is None:
            value = f[attr]
        else:
            ctx.setFeature(f)
            value = exp.evaluate(ctx)
        try:
            value = float(value)
        except (TypeError, ValueError):
            continue
        if value == value and f[field] not in (None, ""):
            rows.append((str(f[field]), value))
    rows.sort(key=lambda x: -x[1])
    out = []
    for name, value in rows[:limit]:
        color = next((rg.symbol().color().name() for rg in r.ranges() if rg.lowerValue() <= value <= rg.upperValue()),
                     None)
        out.append((name, value, color))
    return out if out and out[0][1] > 0 else []


def ranking(lay, rect, rows, st, k, lang, unit=""):
    """Lista de los más altos con barras delgadas, para el espacio que deja libre la simbología."""
    from .map_design_tools import _block, _text, text_format
    x, y, w, h = rect
    title = {"en": "Highest values", "pt": "Valores mais altos", "fr": "Valeurs les plus élevées"}.get(
        lang, "Los más altos")
    _text(lay, title, (x, y, w, 5.5 * k), text_format(9.3 * k, st["accent"], "DemiBold"), "Lista")
    y += 7.0 * k
    step = 7.6 * k
    rows = rows[:max(0, int((h - 7.0 * k) / step))]
    top = max(v for _n, v, _c in rows) if rows else 1.0
    whole = all(float(v).is_integer() or v >= 1000 for _n, v, _c in rows)
    small = text_format(7.6 * k, st["ink"], "Medium")
    for i, (name, value, color) in enumerate(rows):
        shown = S.number(value, lang, 0 if whole else 1) + unit
        short = name if len(name) <= int(w / (2.2 * k)) else name[:int(w / (2.2 * k)) - 1].rstrip() + "…"
        _text(lay, short, (x, y, w * 0.68, 4.2 * k), small, "Lista %d" % (i + 1))
        _text(lay, shown, (x + w * 0.55, y, w * 0.45, 4.2 * k), text_format(7.6 * k, st["muted"], "Medium"),
              "Valor %d" % (i + 1), right=True)
        _block(lay, (x, y + 4.4 * k, w, 1.2 * k), st["rule"], "Fondo %d" % (i + 1))
        _block(lay, (x, y + 4.4 * k, max(w * max(value, 0) / top, 0.4 * k), 1.2 * k),
               st["accent"] if st.get("effect") != "glow" else (color or st["accent"]), "Barra %d" % (i + 1))
        y += step
    return len(rows)


# ------------------------------------------------------------------------------------------------- leyenda bivariada
def bivariate_layer(layers):
    for lyr in layers:
        r = lyr.renderer() if isinstance(lyr, QgsVectorLayer) else None
        if r is not None and r.type() == "categorizedSymbol" and r.classAttribute() == "bivariado":
            return lyr
    return None


def bivariate_names(renderer):
    """Nombres de las dos variables, sacados de la etiqueta «población alto · densidad bajo (3)»."""
    for cat in renderer.categories():
        parts = cat.label().replace("\n", " ").split(" · ")
        if len(parts) == 2:
            return parts[0].rsplit(" ", 1)[0].strip(), parts[1].rsplit(" (", 1)[0].rsplit(" ", 1)[0].strip()
    return "", ""


def bivariate_legend(lay, rect, renderer, st, k, lang):
    """Cuadro de 3 × 3 con sus dos flechas. Devuelve el alto que ocupó."""
    from .map_design_tools import _block, _text, text_format
    from ..core import map_review as R
    x, y, w, h = rect
    first, second = [R.pretty_name(n) if R.looks_like_field(n) else n[:1].upper() + n[1:]
                     for n in bivariate_names(renderer)]
    colors = {_biv_key(c.value()): c.symbol().color().name() for c in renderer.categories()}
    cell = min((w * 0.62) / 3.0, (h - 13.0 * k) / 3.0, 11.0 * k)
    fmt = text_format(7.6 * k, st["ink"], "Medium")
    more = {"en": "More: ", "pt": "Mais: ", "fr": "Plus : "}.get(lang, "Más: ")
    _text(lay, "\u2191 " + more + second, (x, y, w, 4.6 * k), fmt, "Variable 2")
    y += 5.4 * k
    for i in (1, 2, 3):
        for j in (1, 2, 3):
            color = colors.get((i, j))
            if color:
                _block(lay, (x + (i - 1) * cell, y + (3 - j) * cell, cell - 0.35 * k, cell - 0.35 * k), color,
                       "Clase %d-%d" % (i, j))
    y += 3 * cell + 0.8 * k
    _text(lay, "\u2192 " + more + first, (x, y, w, 4.6 * k), fmt, "Variable 1")
    return 5.4 * k + 3 * cell + 5.4 * k


# ------------------------------------------------------------------------------------------------- vecinos de otro color
def neighbor_symbol(lyr, colors, border, width):
    """Símbolo de polígonos donde dos vecinos nunca llevan el mismo color (basta con 4 en casi todos los mapas).
    None si no conviene: un solo polígono, más de 3000 o ninguno que se toque."""
    from qgis.core import QgsFeatureRequest, QgsProperty, QgsSpatialIndex, QgsSymbolLayer
    from ..core import pastel
    if lyr.geometryType() != QgsWkbTypes.PolygonGeometry or not 1 < lyr.featureCount() <= 3000:
        return None
    shapes, index = {}, QgsSpatialIndex()
    request = QgsFeatureRequest()
    request.setNoAttributes()
    for f in lyr.getFeatures(request):
        if f.hasGeometry():
            shapes[f.id()] = f.geometry()
            index.addFeature(f)
    around = {i: set() for i in shapes}
    for i, g in shapes.items():
        engine = None
        for j in index.intersects(g.boundingBox()):
            if j <= i or j not in shapes:
                continue
            if engine is None:
                from qgis.core import QgsGeometry
                engine = QgsGeometry.createGeometryEngine(g.constGet())
                engine.prepareGeometry()
            other = shapes[j]
            if engine.intersects(other.constGet()):
                around[i].add(j)
                around[j].add(i)
    if not any(around.values()):
        return None
    picked = pastel.map_coloring(around, min(4, len(colors)))
    names = list(colors) + [c for c in pastel.CATEGORIES if c not in colors]
    groups = {}
    for i, c in picked.items():
        groups.setdefault(c, []).append(i)
    main = max(groups, key=lambda c: len(groups[c]))
    expr = "CASE " + " ".join("WHEN $id IN (%s) THEN '%s'" % (",".join(str(i) for i in sorted(ids)), names[c])
                              for c, ids in sorted(groups.items()) if c != main) + " ELSE '%s' END" % names[main]
    sym = QgsFillSymbol.createSimple({"color": names[main], "outline_color": border, "outline_width": "%g" % width,
                                      "joinstyle": "round"})
    group = getattr(QgsSymbolLayer, "Property", QgsSymbolLayer)
    prop = getattr(group, "FillColor", None)
    if prop is None:
        prop = getattr(QgsSymbolLayer, "PropertyFillColor")
    sym.symbolLayer(0).setDataDefinedProperty(prop, QgsProperty.fromExpression(expr))
    return sym


# ------------------------------------------------------------------------------------------------- coordenadas
def graticule(mp, st, k):
    """Meridianos y paralelos finos con sus coordenadas por fuera del marco."""
    from qgis.core import QgsCoordinateReferenceSystem, QgsLayoutItemMapGrid
    from ..core import norma
    from .map_design_tools import text_format
    from .normed_layout_tools import _enum
    grid_type = QgsLayoutItemMapGrid
    wgs = QgsCoordinateReferenceSystem("EPSG:4326")
    ext = QgsCoordinateTransform(mp.crs(), wgs, QgsProject.instance()).transformBoundingBox(mp.extent())
    step = norma.geo_interval(min(ext.width(), ext.height()), 4)
    g = grid_type("Coordenadas geográficas", mp)
    g.setCrs(wgs)
    g.setIntervalX(step)
    g.setIntervalY(step)
    g.setStyle(_enum(grid_type, "GridStyle", "Solid"))
    g.setGridLineColor(QColor(60, 60, 75, 70))
    g.setGridLineWidth(0.1 * k)
    g.setFrameStyle(_enum(grid_type, "FrameStyle", "ExteriorTicks"))
    g.setFrameWidth(1.1 * k)
    g.setFramePenSize(0.15 * k)
    g.setAnnotationEnabled(True)
    from .normed_layout_tools import _lang
    west = "W" if _lang() == "en" else "O"
    g.setAnnotationFormat(_enum(grid_type, "AnnotationFormat", "CustomFormat"))
    g.setAnnotationExpression(             # 105°O, 21°30'N: los minutos sólo cuando hacen falta
        "with_variable('m', round(abs(@grid_number) * 60), to_string(floor(@m / 60)) || '°' || "
        "if(@m %% 60 = 0, '', to_string(round(@m %% 60)) || '\u2032') || "
        "if(@grid_axis = 'x', if(@grid_number < 0, '%s', 'E'), if(@grid_number < 0, 'S', 'N')))" % west)
    g.setAnnotationFrameDistance(0.6 * k)
    try:
        g.setAnnotationTextFormat(text_format(6.4 * k, st["muted"]))
    except AttributeError:
        pass
    for side, only in (("Left", "Latitude"), ("Right", "Latitude"), ("Top", "Longitude"), ("Bottom", "Longitude")):
        g.setAnnotationDisplay(_enum(grid_type, "DisplayMode", only + "Only"), _enum(grid_type, "BorderSide", side))
    for side in ("Left", "Right"):
        try:
            g.setAnnotationDirection(_enum(grid_type, "AnnotationDirection", "Vertical"),
                                     _enum(grid_type, "BorderSide", side))
        except AttributeError:
            pass
    mp.grids().addGrid(g)


def to_crs(geometry, source, target):
    geometry.transform(QgsCoordinateTransform(source, target, QgsProject.instance()))
    return geometry
