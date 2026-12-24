"""design_map: un mapa listo para imprimir o compartir, con diseño cuidado (2.48.0).

Arma un layout nuevo con jerarquía de textos, letra propia, simbología ordenada, contexto alrededor (mar y países
vecinos en mapas de escala chica), relieve sombreado para los modelos de elevación, mapa de ubicación, escala, norte y
fuente. Los colores y retoques van en el mapa del layout (estilos propios de ese mapa): las capas del proyecto no
cambian. Con `layout` toma el título, la vista y la fuente de un layout existente y hace una versión nueva al lado.
Medidas, colores y nombres se deciden en `core/map_style.py` (puro).
"""

import base64
import os

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFillSymbol,
    QgsGeometry,
    QgsLayoutItemLabel,
    QgsLayoutItemLegend,
    QgsLayoutItemMap,
    QgsLayoutItemPicture,
    QgsLayoutItemScaleBar,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsLineSymbol,
    QgsMapLayerStyle,
    QgsMarkerSymbol,
    QgsPrintLayout,
    QgsProject,
    QgsRasterLayer,
    QgsRectangle,
    QgsSingleSymbolRenderer,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QSizeF, Qt
from qgis.PyQt.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF

from ..core import map_style as S
from ..core import norma
from ..core.i18n import tr
from ..core.paper import PAPER_SIZES, oriented, parse_orientation, parse_paper
from .layout_tools import _LAST_CREATED, _fit_legend, _item_kind, _items, _manager, _mm, _page_size_mm, \
    layout_names, resolve_layout
from . import map_art_tools as ART
from . import map_effects as FX
from .normed_layout_tools import INSET_TAG, _country_extent, _enum, _lang, _place, _to_tuple, _world_layers, globe_view
from .registry import RISK_EDIT, Param, ToolError

RESOURCES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources")
CONTEXT_FROM = 1500000      # de 1:1 500 000 en adelante los países de QGIS empatan bien con los datos
_FONTS_READY = []
QUIET = [False]             # los mapas en serie y los dashboards abren el diseñador hasta que terminan de armarlo


def load_fonts():
    """Registra las letras que trae Owen (Barlow y Spectral, licencia OFL). Si falta alguna, QGIS usa la siguiente."""
    if _FONTS_READY:
        return
    folder = os.path.join(RESOURCES, "fonts")
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if name.endswith(".ttf"):
            QFontDatabase.addApplicationFont(os.path.join(folder, name))
    _FONTS_READY.append(True)


def _family(kind):
    load_fonts()
    try:
        have = set(QFontDatabase.families())
    except TypeError:                       # Qt5: no es estático
        have = set(QFontDatabase().families())
    names = S.SERIF if kind == "serif" else S.SANS
    return next((n for n in names if n in have), QFont().family()), list(names)


def _weight(name):
    return getattr(QFont, name, None) or getattr(QFont.Weight, name)


def make_font(size, weight="Normal", kind="sans"):
    family, _all = _family(kind)
    font = QFont(family)
    font.setPointSizeF(float(size))
    font.setWeight(_weight(weight))
    return font


def _style_string(font):
    try:
        return QFontDatabase.styleString(font)
    except TypeError:                       # en Qt 5 no es un método estático
        return QFontDatabase().styleString(font)


def text_format(size, color, weight="Normal", kind="sans", halo=None, halo_mm=0.7, spacing=0.0):
    from qgis.core import QgsTextFormat
    font = make_font(size, weight, kind)
    if spacing:
        enum = getattr(QFont, "AbsoluteSpacing", None)
        font.setLetterSpacing(enum if enum is not None else QFont.SpacingType.AbsoluteSpacing, spacing)
    f = QgsTextFormat()
    f.setFont(font)
    f.setNamedStyle(_style_string(font))
    f.setSize(float(size))
    f.setColor(QColor(color))
    try:
        f.setFamilies(_family(kind)[1])
    except AttributeError:                  # antes de QGIS 3.30 no hay letras de reserva
        pass
    if halo:
        b = f.buffer()
        b.setEnabled(True)
        b.setSize(halo_mm)
        b.setColor(QColor(halo))
        b.setOpacity(0.85)
        f.setBuffer(b)
    return f


def _align(name):
    return getattr(Qt, name, None) or getattr(Qt.AlignmentFlag, name)


def _text(lay, text, rect, fmt, item_id, right=False, bottom=False):
    label = QgsLayoutItemLabel(lay)
    label.setText(text)
    label.setTextFormat(fmt)
    label.setMarginX(0)
    label.setMarginY(0)
    label.setHAlign(_align("AlignRight" if right else "AlignLeft"))
    label.setVAlign(_align("AlignBottom" if bottom else "AlignTop"))
    _place(label, rect)
    label.setId(item_id)
    lay.addLayoutItem(label)
    return label


def _block(lay, rect, color, item_id):
    from qgis.core import QgsLayoutItemShape
    shape = QgsLayoutItemShape(lay)
    shape.setShapeType(getattr(QgsLayoutItemShape, "Shape", QgsLayoutItemShape).Rectangle)
    shape.setSymbol(QgsFillSymbol.createSimple({"color": color, "outline_style": "no"}))
    _place(shape, rect)
    shape.setId(item_id)
    lay.addLayoutItem(shape)
    return shape


def _frame(item, color, width):
    from qgis.core import QgsLayoutMeasurement
    item.setFrameEnabled(True)
    item.setFrameStrokeColor(QColor(color))
    item.setFrameStrokeWidth(QgsLayoutMeasurement(width, _mm()))


def north_arrow(lay, linked_map, fill, side):
    """Flecha de norte propia, guardada dentro del layout (se ve igual en otra computadora sin Owen)."""
    pic = QgsLayoutItemPicture(lay)
    pic.setId("Norte")
    with open(os.path.join(RESOURCES, "layout", "norte.svg"), "rb") as fh:
        data = "base64:" + base64.b64encode(fh.read()).decode("ascii")
    try:
        pic.setPicturePath(data, _enum(QgsLayoutItemPicture, "Format", "FormatSVG"))
    except (AttributeError, TypeError):
        pic.setPicturePath(":/images/north_arrows/layout_default_north_arrow.svg")
    pic.setSvgFillColor(QColor(fill))
    pic.setSvgStrokeColor(QColor(side))
    if linked_map is not None:
        pic.setLinkedMap(linked_map)
    return pic


def _title_size(text, width_mm, k, kind):
    """(puntos, renglones) para que el título quepa: primero se achica un poco; si no, dos renglones."""
    for lines, sizes in ((1, (25, 23, 21, 19)), (2, (21, 19, 17, 15, 13, 11))):
        for size in sizes:
            fm = QFontMetricsF(make_font(100, "Bold" if kind == "sans" else "DemiBold", kind))
            # ancho a 100 pt en puntos de pantalla → mm a `size` pt
            em = fm.horizontalAdvance(text) / max(fm.height(), 1.0) * (size * k * 0.3528 * 1.2)
            if em <= width_mm * (0.98 if lines == 1 else 1.8):
                return size * k, lines
    return 11 * k, 2


# ------------------------------------------------------------------------------------------------- estilos del mapa
def _is_default(lyr, any_color=False):
    """¿La capa conserva el símbolo sencillo con color al azar que pone QGIS al cargarla? Con `any_color` también vale
    si después le cambiaron el color (al pedir una paleta para todo el mapa)."""
    r = lyr.renderer()
    if r is None or r.type() != "singleSymbol" or r.symbol() is None or r.symbol().symbolLayerCount() != 1:
        return False
    if any_color and r.symbol().symbolLayer(0).layerType() in ("SimpleLine", "SimpleFill", "SimpleMarker"):
        return True
    mark = lyr.customProperty("owen_color")
    if mark and QColor(str(mark)) == r.symbol().color():
        return False                                    # color pedido por la persona
    if abs(r.symbol().opacity() - 1.0) > 0.001:
        return False
    sl = r.symbol().symbolLayer(0)
    kind = sl.layerType()
    if kind == "SimpleLine":
        return abs(sl.width() - 0.26) < 0.011 and not sl.useCustomDashPattern()
    if kind in ("SimpleFill", "SimpleMarker"):
        stroke = sl.strokeColor()
        plain = (stroke.red(), stroke.green(), stroke.blue()) == (35, 35, 35)
        return plain and (abs(sl.strokeWidth() - 0.26) < 0.011 if kind == "SimpleFill" else abs(sl.size() - 2) < 0.01)
    return False


def _design_symbol(lyr, st, key, index, k, many=False, under=False):
    role = S.role_of(lyr.name())
    color = S.layer_color(role, st, key)
    geom = lyr.geometryType()
    count = lyr.featureCount()
    if st.get("art") in S.RELIEF and geom == QgsWkbTypes.PolygonGeometry and role not in ("water", "building"):
        return ART.hollow(st, k, role)      # el relieve es el protagonista: los polígonos sólo llevan contorno
    if st.get("effect") == "glow":
        if geom == QgsWkbTypes.PolygonGeometry:
            thin = 0.16 if 0 <= count <= 400 else 0.06
            if role == "limit":
                return FX.glow_fill("0,0,0,0", color, 0.3 * k, k)
            return FX.glow_fill(color or st["fills"][index % len(st["fills"])], st["edge"], thin * k, k)
        if geom == QgsWkbTypes.LineGeometry:
            width = {"contour": 0.08, "river": 0.2, "road": 0.22}.get(role, 0.22) * (0.5 if count > 3000 else 1.0)
            return FX.glow_line(color or st["line"], width * k, count, k)
        return FX.glow_point(color or st["point"], (2.0 if 0 <= count <= 150 else 1.3 if count <= 1500 else 0.7) * k, k)
    if geom == QgsWkbTypes.PolygonGeometry:
        line = 0.25 if 0 <= count <= 400 else 0.1 if count <= 5000 else 0.04
        if role == "limit":
            sym = QgsFillSymbol.createSimple({"style": "no", "outline_color": color, "outline_width": 0.4 * k})
            return ART.by_hand(sym, k, True) if st.get("hand") else sym
        if many and color is None and (key in ("pastel", "recorte", "academico", "acuarela", "boceto", "bloques") or "wada" in st):
            tones = [FX._mix(c, st["map"], 0.45 if under else 0.0) for c in st["fills"][:4]] if "wada" in st else \
                st["fills"][:4] if key != "pastel" else ("#A9D3EA", "#F9E58F", "#A6D8B0", "#CFC2E8")
            sym = FX.neighbor_symbol(lyr, tones, st["border"], (0.12 if st.get("grid") else line) * k)
            if sym is not None:
                return sym
        return QgsFillSymbol.createSimple({
            "color": color or st["fills"][index % len(st["fills"])], "outline_color": st["border"],
            "outline_width": "%g" % ((0 if role == "building" else line) * k),
            "outline_style": "no" if role == "building" else "solid", "joinstyle": "round"})
    if geom == QgsWkbTypes.LineGeometry:
        width = {"contour": 0.13, "river": 0.35, "road": 0.4, "limit": 0.35}.get(role, 0.4)
        if count > 3000:
            width *= 0.55
        props = {"color": color or st["line"], "width": "%g" % (width * k), "capstyle": "round", "joinstyle": "round"}
        if role == "limit":
            props["line_style"] = "dash"
        sym = QgsLineSymbol.createSimple(props)
        return ART.by_hand(sym, k) if st.get("hand") and role != "limit" and count <= 4000 else sym
    size = 2.6 if 0 <= count <= 150 else 1.8 if count <= 1500 else 1.0
    return QgsMarkerSymbol.createSimple({
        "name": "circle", "color": color or st["point"], "outline_color": st.get("point_edge") or st["halo"], "size": "%g" % (size * k),
        "outline_width": "%g" % ((0.35 if size > 1.5 else 0.12) * k)})


def _soften(symbol, st, count, k):
    """Quita el contorno negro de QGIS de un relleno de color: un filete fino del color del fondo separa mejor."""
    width = 0.2 if count <= 400 else 0.08 if count <= 5000 else 0.0
    for i in range(symbol.symbolLayerCount()):
        sl = symbol.symbolLayer(i)
        if sl.layerType() == "SimpleFill":
            c = sl.strokeColor()
            if (c.red(), c.green(), c.blue()) == (35, 35, 35):
                sl.setStrokeColor(QColor(st["border"]))
                sl.setStrokeWidth(width * k)
                if not width:
                    sl.setStrokeStyle(getattr(Qt, "NoPen", None) or Qt.PenStyle.NoPen)


def _tidy_classes(lyr, st, lang, k, chars, colors=True):
    """Clases con números legibles, renglones cortos y contornos suaves. Devuelve True si cambió algo."""
    r = lyr.renderer()
    kind = r.type() if r is not None else ""
    polygons = lyr.geometryType() == QgsWkbTypes.PolygonGeometry
    count = max(lyr.featureCount(), 0)
    if kind == "graduatedSymbol":
        for i, rng in enumerate(r.ranges()):
            label = S.range_label(rng.lowerValue(), rng.upperValue(), lang) if S.is_auto_label(rng.label()) else \
                S.wrap(rng.label(), chars)
            r.updateRangeLabel(i, label or rng.label())
            if polygons and colors:
                sym = rng.symbol().clone()
                _soften(sym, st, count, k)
                r.updateRangeSymbol(i, sym)
        return True
    if kind == "categorizedSymbol":
        for i, cat in enumerate(r.categories()):
            r.updateCategoryLabel(i, S.wrap(cat.label(), chars))
            if polygons and colors:
                sym = cat.symbol().clone()
                _soften(sym, st, count, k)
                r.updateCategorySymbol(i, sym)
        return True
    if kind == "singleSymbol" and polygons and colors:
        sym = r.symbol().clone()
        _soften(sym, st, count, k)
        r.setSymbol(sym)
        return True
    return False


def number_labels(mp, layers, lang):
    """En el mapa con norma sólo se arreglan los números de la leyenda (los colores no se tocan)."""
    overrides = {}
    for lyr in layers:
        r = lyr.renderer() if isinstance(lyr, QgsVectorLayer) else None
        if r is not None and r.type() == "graduatedSymbol":
            clone = lyr.clone()
            _tidy_classes(clone, S.STYLES["claro"], lang, 1.0, 34, colors=False)
            data = QgsMapLayerStyle()
            data.readFromLayer(clone)
            overrides[lyr.id()] = data.xmlData()
    if overrides:
        mp.setLayerStyleOverrides(overrides)
        mp.setKeepLayerStyles(True)


_NAME_FIELDS = ("nomgeo", "nom_mun", "nom_ent", "nom_loc", "nombre", "nom", "name", "municipio", "estado", "localidad")


def _name_field(lyr):
    from ..core.text import normalize
    fields = [f.name() for f in lyr.fields()]
    for want in _NAME_FIELDS:
        for f in fields:
            if normalize(f) == want:
                return f
    return next((f for f in fields if normalize(f).startswith(("nom", "name"))), None)


def _placement(name):
    try:                                    # en QgsPalLayerSettings «OverPoint» es ambiguo desde QGIS 3.26
        from qgis.core import Qgis
        return getattr(Qgis.LabelPlacement, name)
    except (ImportError, AttributeError):
        from qgis.core import QgsPalLayerSettings
        return _enum(QgsPalLayerSettings, "Placement", name)


def _add_labels(lyr, st, k, caps):
    """Nombres de las entidades con halo; sólo si la capa no traía etiquetas y son pocas."""
    from qgis.core import QgsPalLayerSettings, QgsVectorLayerSimpleLabeling
    field = _name_field(lyr)
    if not field or lyr.labelsEnabled() or not 0 < lyr.featureCount() <= 60:
        return False
    s = QgsPalLayerSettings()
    s.fieldName = field
    if caps:
        s.setFormat(text_format(6.2 * k, st["ink"], "Medium", halo=st["halo"], halo_mm=0.45 * k, spacing=0.3))
        s.placement = _placement("OverPoint")
        s.centroidWhole = True
        s.centroidInside = True
        s.priority = 3
    else:
        s.setFormat(text_format(7.2 * k, st["ink"], "DemiBold", halo=st["halo"], halo_mm=0.6 * k))
        if lyr.geometryType() == QgsWkbTypes.PointGeometry:
            s.placement = _placement("OrderedPositionsAroundPoint")
            s.dist = 1.1 * k
        s.priority = 8
    if caps:        # si los polígonos estorban, los estados vecinos le quitan el lugar al nombre
        s.obstacleSettings().setIsObstacle(False)
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))
    lyr.setLabelsEnabled(True)
    return True


def _hypsometric(clone, st, unit_text, lang):
    """Tintas de altura continuas entre el mínimo y el máximo reales (percentiles, sin valores extremos)."""
    from qgis.core import QgsColorRampShader, QgsRasterMinMaxOrigin, QgsRasterShader, QgsSingleBandPseudoColorRenderer
    provider = clone.dataProvider()
    low, high = provider.cumulativeCut(1, 0.002, 0.998, provider.extent(), 250000)[:2]
    if not high > low:
        return False
    stops = st["relief"]
    fn = QgsColorRampShader(low, high)
    fn.setColorRampType(_enum(QgsColorRampShader, "Type", "Interpolated"))
    fn.setColorRampItemList([
        QgsColorRampShader.ColorRampItem(low + (high - low) * i / (len(stops) - 1.0), QColor(c), "")
        for i, c in enumerate(stops)])
    try:
        from qgis.core import QgsColorRampLegendNodeSettings
        opts = QgsColorRampLegendNodeSettings()
        opts.setMinimumLabel("%s %s" % (norma.group_thousands(low, lang), unit_text))
        opts.setMaximumLabel("%s %s" % (norma.group_thousands(high, lang), unit_text))
        opts.setOrientation(getattr(Qt, "Horizontal", None) or Qt.Orientation.Horizontal)
        fn.setLegendSettings(opts)
    except (ImportError, AttributeError):
        pass
    shader = QgsRasterShader(low, high)
    shader.setRasterShaderFunction(fn)
    renderer = QgsSingleBandPseudoColorRenderer(provider, 1, shader)
    renderer.setClassificationMin(low)
    renderer.setClassificationMax(high)
    origin = QgsRasterMinMaxOrigin()
    renderer.setMinMaxOrigin(origin)
    clone.setRenderer(renderer)
    return True


def _z_factor(lyr, denominator):
    z = 1.0 if denominator < 100000 else 1.5 if denominator < 400000 else 2.5 if denominator < 1500000 else 5.0
    return z / 111120.0 if lyr.crs().isGeographic() else z      # se calcula en la retícula original: grados → metros


def _shade_layer(lyr, denominator, dark):
    """Copia privada del modelo de elevación con sombreado, para fundirla encima de las tintas."""
    from qgis.core import QgsHillshadeRenderer
    from qgis.PyQt.QtGui import QPainter
    shade = QgsRasterLayer(lyr.source(), "Relieve - %s" % lyr.name(), lyr.providerType())
    if not shade.isValid():
        return None
    r = QgsHillshadeRenderer(shade.dataProvider(), 1, 315, 45)
    r.setZFactor(_z_factor(lyr, denominator))
    r.setMultiDirectional(denominator >= 400000)
    shade.setRenderer(r)
    mode = "CompositionMode_HardLight" if dark else "CompositionMode_Multiply"
    shade.setBlendMode(getattr(QPainter, mode, None) or getattr(QPainter.CompositionMode, mode))
    if not dark:
        shade.brightnessFilter().setBrightness(45)
        shade.brightnessFilter().setContrast(15)
    shade.renderer().setOpacity(0.75 if dark else 0.85)
    from qgis.core import QgsBilinearRasterResampler
    shade.resampleFilter().setZoomedInResampler(QgsBilinearRasterResampler())
    shade.setCustomProperty(INSET_TAG, True)
    return shade


def _keep_layout(lay):
    """Función que vuelve a poner el layout que se reemplazó."""
    from qgis.core import QgsReadWriteContext
    from qgis.PyQt.QtXml import QDomDocument
    doc = QDomDocument("owen")
    doc.appendChild(lay.writeXml(doc, QgsReadWriteContext()))

    def restore():
        again = QgsPrintLayout(QgsProject.instance())
        again.readXml(doc.documentElement(), doc, QgsReadWriteContext())
        _manager().addLayout(again)
    return restore


def _lighter(color):
    return FX._mix(color, "#FFFFFF", 0.07)


def _is_basemap(lyr):
    return lyr.providerType() in ("wms", "arcgismapserver", "vectortile") or type(lyr).__name__ == "QgsVectorTileLayer"


def _context_layers(st, k):
    """Países y estados del mapa del mundo de QGIS como fondo discreto (tierra y límites)."""
    out = []
    for lyr in _world_layers(None, None):
        states = "estados" in lyr.name()
        lyr.setName("Contexto - %s" % ("estados" if states else "países"))
        if states:
            lyr.renderer().setSymbol(QgsFillSymbol.createSimple({
                "style": "no", "outline_color": st["land_line"], "outline_width": "%g" % (0.08 * k)}))
        else:
            FX.coast(lyr, st, k, 0.22 * k)
            if st.get("effect") == "paper":
                FX.paper_effect(lyr.renderer(), k, inner=False)
        out.append(lyr)
    return out             # estados encima de países


# ----------------------------------------------------------------------------------------------------- layout previo
def _read_layout(lay):
    """Lo que vale la pena conservar de un layout: título, subtítulo, fuente, autor, mapa principal y hoja."""
    from ..core import map_review as R
    out = {"map": None}
    texts, best = [], 0.0
    for i in _items(lay):
        kind = _item_kind(i)
        if kind == "map":
            size = i.sizeWithUnits()
            if size.width() * size.height() > best:
                best, out["map"] = size.width() * size.height(), i
        elif kind == "label" and i.text().strip():
            texts.append(i)
    rest = []
    for i in texts:
        text, ident = i.text().strip(), (i.id() or "").lower()
        if R.is_source_text(text):
            line = next((ln for ln in text.splitlines() if R.is_source_text(ln)), text)
            out.setdefault("source", line.split(":", 1)[-1].strip().rstrip("."))
        elif ident in ("subtítulo", "subtitulo"):
            out["subtitle"] = text
        elif not R.has_scale_text(text) and "[%" not in text:
            rest.append((("tulo" in ident or "title" in ident), i.textFormat().size(), text))
        for ln in text.splitlines():
            if ln.lower().startswith(("elaboró:", "made by:", "elaborou:", "réalisé par")):
                out["author"] = ln.split(":", 1)[1].strip()
    if rest:
        out["title"] = max(rest, key=lambda r: (r[0], r[1]))[2].replace("\n", " ")
    return out


def _data_extent(layers, pcrs, view):
    """La vista actual; si la vista abarca de sobra los datos, los datos con un poco de aire."""
    project = QgsProject.instance()
    boxes = []
    for lyr in layers:
        if _is_basemap(lyr) or lyr.extent().isEmpty():
            continue
        main = isinstance(lyr, QgsRasterLayer) or lyr.geometryType() == QgsWkbTypes.PolygonGeometry
        bb = QgsCoordinateTransform(lyr.crs(), pcrs, project).transformBoundingBox(lyr.extent())
        boxes.append((main, bb))
    if not boxes:
        return view
    use = [bb for main, bb in boxes if main] or [bb for _m, bb in boxes]
    total = QgsRectangle(use[0])
    for bb in use[1:]:
        total.combineExtentWith(bb)
    if view.isEmpty() or not view.isFinite() or view.contains(total):
        return total
    return view


# ----------------------------------------------------------------------------------------------------------- leyenda
def _legend_rows(layers):
    """Renglones que tendrá la simbología, para darle el alto justo cuando va abajo del mapa."""
    rows = 1
    for lyr in layers:
        r = lyr.renderer() if isinstance(lyr, QgsVectorLayer) else None
        n = len(r.ranges()) if r is not None and r.type() == "graduatedSymbol" else \
            len(r.categories()) if r is not None and r.type() == "categorizedSymbol" else 0
        rows += n + 1 if n else 1 if r is not None else 0 if _is_basemap(lyr) else 3
    return rows


def _legend_formats(legend, st, size, k):
    from .normed_layout_tools import legend_components
    kind = "serif" if st["title"] == "serif" else "sans"
    title, group, sub, item = legend_components()
    for comp, fmt in (
            (title, text_format(size + 0.5 * k, st["accent"], "DemiBold", kind)),
            (group, text_format(size, st["muted"], "DemiBold")),
            (sub, text_format(size, st["ink"], "DemiBold")),
            (item, text_format(size, st["ink"]))):
        try:
            legend.rstyle(comp).setTextFormat(fmt)
        except AttributeError:
            legend.setStyleFont(comp, fmt.font())
            legend.setFontColor(QColor(st["ink"]))      # QGIS 3.28 tiene un solo color para toda la leyenda
    ratio = size / 8.5
    legend.setSymbolHeight(3.6 * ratio)
    legend.setSymbolWidth(6.4 * ratio)
    legend.setBoxSpace(0)


def legend_card(legend):
    """Leyenda suelta sobre el mapa: letra legible y tarjeta blanca para que no se confunda con lo de abajo."""
    _legend_formats(legend, dict(S.STYLES["claro"], accent=S.STYLES["claro"]["ink"]), 9.0, 1.0)
    legend.setBoxSpace(2.5)
    legend.setBackgroundEnabled(True)
    legend.setBackgroundColor(QColor(255, 255, 255, 225))


def _build_legend(lay, mp, layers, rect, st, k, lang, title, side, flat=()):
    """Leyenda que cabe en su lugar: baja la letra y, si hay ancho, usa columnas. Devuelve (leyenda, cabe)."""
    from qgis.core import QgsMapLayerLegendUtils
    from ..core import map_review as R
    x, y, w, h = rect
    legend = QgsLayoutItemLegend(lay)
    legend.setId("Simbología")
    legend.setTitle(title)
    legend.setAutoUpdateModel(False)
    legend.setLinkedMap(mp)
    legend.setWrapString("\n")
    root = legend.model().rootGroup()
    root.removeAllChildren()
    chars = int(w / (1.62 * k)) if side == "right" else 34
    for lyr in layers:
        node = root.addLayer(lyr)
        name = R.pretty_name(lyr.name()) if R.looks_like_field(lyr.name()) else lyr.name()
        node.setCustomProperty("legend/title-label", S.wrap(name[:1].upper() + name[1:], chars))
    legend.model().setLayerStyleOverrides(mp.layerStyleOverrides())
    for node in root.findLayers():
        legend.model().refreshLayerLegend(node)
        if node.layerId() in flat:
            node.setCustomProperty("legend/title-style", "hidden")
            QgsMapLayerLegendUtils.setLegendNodeOrder(node, [0])
            QgsMapLayerLegendUtils.setLegendNodeUserLabel(node, 0, node.customProperty("legend/title-label"))
            if flat[node.layerId()] is not None:
                QgsMapLayerLegendUtils.setLegendNodeCustomSymbol(node, 0, flat[node.layerId()])
            legend.model().refreshLayerLegend(node)
        # el ráster de una banda trae un renglón «Banda 1 (Gray)» que no dice nada
        if isinstance(node.layer(), QgsRasterLayer) and node.layer().bandCount() == 1:
            nodes = legend.model().layerLegendNodes(node)
            if len(nodes) >= 2 and type(nodes[0]).__name__ == "QgsSimpleLegendNode":
                QgsMapLayerLegendUtils.setLegendNodeOrder(node, list(range(1, len(nodes))))
                if type(nodes[1]).__name__ == "QgsColorRampLegendNode":
                    QgsMapLayerLegendUtils.setLegendNodeSymbolSize(node, 1, QSizeF(min(w, 52.0 * k), 3.2 * k))
                legend.model().refreshLayerLegend(node)
    lay.addLayoutItem(legend)
    # sólo las clases que se ven; además así QGIS vuelve a leer los estilos del mapa al reabrir el proyecto
    legend.setLegendFilterByMapEnabled(True)
    legend.setBackgroundEnabled(False)
    legend.attemptMove(QgsLayoutPoint(x, y, _mm()))
    fits = False
    for size in (8.8, 8.2, 7.6, 7.0, 6.4, 5.8, 5.2):
        for cols in ((1,) if side == "right" else (1, 2, 3)):
            legend.setColumnCount(cols)
            legend.setSplitLayer(cols > 1)
            _legend_formats(legend, st, size * k, k)
            _fit_legend(lay, legend)
            now = legend.sizeWithUnits()
            fits = now.width() <= w + 0.5 and now.height() <= h + 0.5
            if fits:
                break
        if fits:
            break
    if not fits:                            # demasiadas clases: que al menos no tape lo demás
        legend.setResizeToContents(False)
        _place(legend, rect)
    return legend, fits


def register(qtools):
    reg = qtools.registry
    sizes = ", ".join(PAPER_SIZES)

    @reg.tool("design_map",
              "Mapa bonito y listo para imprimir o compartir en un paso: layout nuevo con título, mapa, simbología "
              "ordenada, ubicación, escala, norte y fuente. style: claro, oscuro, atlas (papel crema), pastel (mapas "
              "estadísticos), brillo (líneas y puntos luminosos), recorte (papel recortado con sombra), "
              "suizo (relieve) o academico (contornos finos y coordenadas); con dibujo de terreno, que Owen consigue solo: "
              "dramatico, cartel, iluminado (curvas de Tanaka), plumilla (achurado a tinta), fantasia (Tierra Media), crestas, "
              "marino (fondo del mar); con las capas que haya: acuarela, boceto, bloques, tipografico; «john nelson» elige el "
              "que va con los datos. symbols dibuja una capa con una simbología especial (punto de cruz, grabado en madera…). focus resalta un lugar y apaga lo demás. palette usa colores de Sanzo Wada. size: %s, o "
              "para pantalla cuadrado (redes sociales), historia o presentacion. Con layout rediseña uno que ya "
              "existe (hace una copia). No cambia las capas del proyecto." % sizes,
              [Param("title", "string", "título (si no, el del proyecto o la capa principal)", required=False),
               Param("subtitle", "string", "subtítulo", required=False),
               Param("layer", "string", "capa que se muestra completa (si no, la vista actual)", required=False),
               Param("layers", "array", "sólo estas capas (si no, las visibles)", required=False),
               Param("layout", "string", "layout existente que se rediseña", required=False),
               Param("style", "string", "claro | oscuro | atlas | pastel | brillo | recorte | suizo | academico | " + " | ".join(
                   S.RELIEF + S.FILTERS + ("tipografico",)), required=False,
                     default="claro"),
               Param("size", "string", "hoja o formato de pantalla", required=False, default="carta"),
               Param("orientation", "string", "vertical | horizontal (si no, según el área)", required=False),
               Param("scale", "number", "escala, p. ej. 50000", required=False),
               Param("author", "string", "quién lo elaboró", required=False),
               Param("source", "string", "fuente (si no, se deduce de las capas)", required=False),
               Param("inset", "boolean", "incluir el mapa de ubicación", required=False, default=True),
               Param("labels", "boolean", "poner nombres si las capas no tienen etiquetas", required=False,
                     default=True),
               Param("focus", "string", "lugar que se resalta, p. ej. Jalisco", required=False),
               Param("focus_effect", "string", "cómo se ve ese lugar: " + " | ".join(S.EFFECTS), required=False),
               Param("symbols", "string", "simbología especial de una capa: «cruz» (punto de cruz) o «madera:Municipios, rio:Ríos». Hay: " +
                     ", ".join(S.SYMBOLS), required=False),
               Param("texture", "string", "papel sobre la hoja: %s o no" % " | ".join(S.TEXTURES), required=False),
               Param("view", "string", "vista del planeta: " + " | ".join(S.VIEWS), required=False),
               Param("oblique", "boolean", "relieve en vista oblicua: las montañas se levantan", required=False),
               Param("timeline", "string", "campo de fecha para poner barras por año al pie, o sí", required=False),
               Param("size_by", "string", "campo numérico que da el tamaño de los puntos", required=False),
               Param("ranking", "boolean", "lista de los valores más altos (mapas por clases)", required=False),
               Param("palette", "string", "colores de Sanzo Wada: número de combinación (1 a 348) o cómo son, p. ej. "
                                          "«verdes suaves», «terroso»", required=False),
               Param("replace", "boolean", "con layout: ponerlo en su lugar en vez de hacer una copia", required=False,
                     default=False),
               Param("keep_colors", "boolean", "dejar los colores tal como están", required=False, default=False)],
              risk=RISK_EDIT, aliases={"titulo": "title", "subtitulo": "subtitle", "capa": "layer", "estilo": "style",
                                       "tamano": "size", "paper": "size", "escala": "scale", "autor": "author",
                                       "fuente": "source", "name": "title", "theme": "style", "enfoque": "focus",
                                       "resaltar": "focus", "highlight": "focus", "paleta": "palette", "combinacion": "palette",
                                       "wada": "palette", "efecto": "focus_effect", "effect": "focus_effect", "textura": "texture", "vista": "view", "simbologia": "symbols", "simbolos": "symbols",
                                       "symbology": "symbols", "recipe": "symbols", "receta": "symbols",
                                       "projection": "view", "proyeccion": "view", "oblicuo": "oblique", "tiempo": "timeline",
                                       "tamano_por": "size_by", "colors": "palette", "colores": "palette"})
    def design_map(title=None, subtitle=None, layer=None, layers=None, layout=None, style="claro", size="carta",
                   orientation=None, scale=None, author=None, source=None, inset=True, labels=True, focus=None, ranking=None, palette=None,
                   replace=False, keep_colors=False, focus_effect=None, texture=None, view=None, oblique=None, timeline=None,
                   size_by=None, symbols=None):
        from ..core import map_review as R
        lang = _lang()
        t = norma.texts(lang)
        project = QgsProject.instance()
        pcrs = project.crs()
        shown_now = [n.layer() for n in project.layerTreeRoot().findLayers() if n.isVisible() and n.layer() is not None]
        if S.NELSON.search(S.normalize(str(style or ""))):
            kinds = {("point", "line", "polygon")[int(getattr(ly.geometryType(), "value", ly.geometryType()))] for ly in shown_now
                     if isinstance(ly, QgsVectorLayer) and ly.geometryType() in (
                         QgsWkbTypes.PointGeometry, QgsWkbTypes.LineGeometry, QgsWkbTypes.PolygonGeometry)}
            style = S.nelson_style(kinds, any(ART.is_terrain(ly) for ly in shown_now))
        key = S.parse_style(style)
        view = S.parse_view(view) if view else None
        effect = S.parse_effect(focus_effect) if focus_effect else None
        if oblique and S.STYLES[key].get("art") not in S.RELIEF:
            key = "dramatico"               # sólo el relieve se puede levantar
        st, wada_text = S.STYLES[key], None
        if palette not in (None, "", False):
            try:
                st, wada_text = S.with_palette(key, palette)
            except ValueError as exc:
                raise ToolError(str(exc))
            keep_colors = False
        dark = st.get("like", key) == "oscuro"
        if view and st.get("art") in S.RELIEF:
            raise ToolError("El estilo %s dibuja el terreno de una zona y no sirve para ver el planeta. Con el globo o los polos usa "
                            "brillo, oscuro, atlas, acuarela o boceto." % key)
        old, base = {}, None
        if layout:
            base = resolve_layout(layout)
            old = _read_layout(base)
        # ---- capas
        visible = [n.layer() for n in project.layerTreeRoot().findLayers()
                   if n.isVisible() and n.layer() is not None and not n.layer().customProperty(INSET_TAG)]
        if old.get("map") is not None and old["map"].keepLayerSet() and old["map"].layers():
            visible = [ly for ly in old["map"].layers() if not ly.customProperty(INSET_TAG)] or visible
        if layers:
            visible = [qtools.resolve_layer(ref) for ref in layers]
        if not visible:
            raise ToolError("No hay capas visibles: carga o enciende una capa y te hago el mapa.")
        special = {}
        if symbols not in (None, "", False):
            from . import map_symbols as SYM
            try:
                special = SYM.choose(qtools, S.parse_symbols(symbols), visible)
            except ValueError as exc:
                raise ToolError(str(exc))
        flat = {}                           # capa → símbolo propio en la leyenda, o None si basta un renglón
        # ---- lugar que se resalta
        place, outline = None, False
        if focus:
            finder = _world_layers(qtools, lang)
            try:
                place = FX.find_place(focus, visible, finder)
                if place is not None:
                    place = (FX.to_crs(QgsGeometry(place[0]), place[1].crs(), pcrs), place[2])
            finally:
                for ly in finder:
                    project.removeMapLayer(ly.id())
            if place is None:
                raise ToolError("No encontré «%s» para resaltarlo: revisa el nombre o carga una capa que lo tenga."
                                % focus)
        elif effect == "despegado":         # sin lugar: se despega el contorno de toda la capa de polígonos
            whole = next((ly for ly in ([qtools.resolve_layer(layer)] if layer else []) + visible if isinstance(ly, QgsVectorLayer) and
                          ly.geometryType() == QgsWkbTypes.PolygonGeometry), None)
            if whole is None or not 0 < whole.featureCount() <= 5000:
                raise ToolError("¿Qué lugar despego? Dime por ejemplo: haz un mapa donde Jalisco tenga la orilla despegada.")
            union = QgsGeometry.unaryUnion([f.geometry() for f in whole.getFeatures()])
            if not union.isEmpty():
                shape = FX.to_crs(union, whole.crs(), pcrs)
                box = shape.boundingBox()
                small = shape.simplify(max(box.width(), box.height()) / 2500.0)       # la sombra repite el contorno: con toda la costa tarda
                place = (small if not small.isEmpty() else shape, whole.name())
                outline = True
        # ---- extensión y SRC (los grados y Web Mercator no sirven para medir)
        main_layer = qtools.resolve_layer(layer) if layer else None
        if main_layer is not None:
            if main_layer not in visible:
                visible.insert(0, main_layer)
            extent = QgsCoordinateTransform(main_layer.crs(), pcrs, project).transformBoundingBox(main_layer.extent())
        elif old.get("map") is not None:
            extent = QgsCoordinateTransform(old["map"].crs(), pcrs, project).transformBoundingBox(old["map"].extent())
        else:
            extent = _data_extent(visible, pcrs, qtools.active_canvas().extent())
        if place is not None and not outline:
            box = place[0].boundingBox()
            wide = max(box.width() / max(extent.width(), 1e-9), box.height() / max(extent.height(), 1e-9))
            if extent.isEmpty() or not extent.contains(box) or wide < 0.2:      # fuera de la vista o muy chico
                extent = QgsRectangle(box)
                extent.scale(2.2)
        if extent.isEmpty() or not extent.isFinite():
            raise ToolError("No hay nada que mostrar: carga una capa o acerca la vista al área del mapa.")
        wgs = QgsCoordinateReferenceSystem("EPSG:4326")
        to_wgs = QgsCoordinateTransform(pcrs, wgs, project)
        center = to_wgs.transform(extent.center())
        map_crs = pcrs
        if pcrs.isGeographic() or pcrs.authid() in ("EPSG:3857", "EPSG:900913"):
            box = to_wgs.transformBoundingBox(extent)
            if box.width() <= 9:
                map_crs = QgsCoordinateReferenceSystem("EPSG:%d" % norma.utm_zone(center.x(), center.y())[2])
            elif box.width() < 100:         # país o región: áreas correctas, centrada en los datos
                map_crs = QgsCoordinateReferenceSystem.fromProj(
                    "+proj=laea +lat_0=%.2f +lon_0=%.2f +datum=WGS84 +units=m +no_defs" % (center.y(), center.x()))
        if view:
            map_crs, map_extent = ART.world_view(view, [ly for ly in visible if not _is_basemap(ly)], project)
            if timeline not in (None, "", False):       # el planeta sube para no quedar detrás de las barras
                map_extent.setYMinimum(map_extent.yMinimum() - .32 * map_extent.height())
        else:
            map_extent = QgsCoordinateTransform(pcrs, map_crs, project).transformBoundingBox(extent)
        # ---- hoja
        screen = S.parse_screen(size)
        if screen:
            paper, (pw, ph) = screen
            orient = "horizontal" if pw > ph * 1.05 else "vertical"
        else:
            parsed = parse_paper(size or "carta")
            if not parsed:
                raise ToolError("No conozco el tamaño '%s'. Usa: %s, cuadrado, historia o presentacion." % (size, sizes))
            paper = parsed[0]
            orient = parse_orientation(orientation or "") or norma.auto_orientation(map_extent.width(),
                                                                                    map_extent.height())
            pw, ph = oriented(parsed[1], orient)
        k = S.unit(pw, ph, bool(screen))
        # ---- textos
        title = (title or "").strip() or old.get("title") or project.title() or \
            R.title_for("", [ly.name() for ly in visible], lang)
        subtitle = (subtitle or "").strip() or old.get("subtitle") or ""
        author = (author or "").strip() or old.get("author") or ""
        name, i = title, 2
        replace = bool(replace and base is not None)
        if replace:
            name = base.name()
        while name in layout_names() and not replace:
            name, i = "%s %d" % (title, i), i + 1
        width = pw - 24.0 * k
        screen_small = paper in ("cuadrado", "historia")
        points, lines = _title_size(title, width, k, st["title"])
        world_ok = inset and not view and paper not in ("cuadrado", "historia")
        b = S.frames(pw, ph, k, bool(subtitle), world_ok, lines, _legend_rows(visible))

        if st.get("grid"):                  # lugar para las coordenadas alrededor del mapa
            x, y, w, h = b["map"]
            air = 4.2 * k
            b["map"] = (x + air, y + air, w - 2 * air, h - 2 * air)
            nx, ny, nw, nh = b["north"]
            b["north"] = (nx - air, ny + air, nw, nh)
        lay = QgsPrintLayout(project)
        lay.initializeDefaults()
        lay.setName(name)
        lay.pageCollection().pages()[0].setPageSize(QgsLayoutSize(pw, ph, _mm()))
        lay.pageCollection().setPageStyleSymbol(QgsFillSymbol.createSimple({"color": st["page"],
                                                                            "outline_style": "no"}))
        private = []
        changed = []
        cv, result, extra_credits = None, ART.Result(), []

        def add_private(ly):
            project.addMapLayer(ly, False)
            private.append(ly)
            return ly
        try:
            # ---- mapa
            mp = QgsLayoutItemMap(lay)
            mp.setId("Mapa")
            lay.addLayoutItem(mp)
            _place(mp, b["map"])
            mp.setCrs(map_crs)
            mp.setExtent(map_extent)
            _place(mp, b["map"])
            if (main_layer is not None or old.get("map") is None) and not view:
                map_extent.scale(1.05)
            mp.zoomToExtent(map_extent)
            wanted = float(scale) if scale else S.fine_scale(mp.scale())
            if wanted and (scale or old.get("map") is None) and not (view and not scale):
                mp.setScale(wanted)
            denominator = mp.scale()
            # ---- estilo de cada capa, sólo dentro de este mapa
            chars = int(b["legend"][2] / (1.75 * k)) if b["side"] == "right" else 30
            overrides, shades = {}, {}
            polygons = [ly for ly in visible if isinstance(ly, QgsVectorLayer) and
                        ly.geometryType() == QgsWkbTypes.PolygonGeometry]
            has_points = any(isinstance(ly, QgsVectorLayer) and ly.geometryType() == QgsWkbTypes.PointGeometry and
                             _name_field(ly) and 0 < ly.featureCount() <= 60 for ly in visible)
            # con algo encima, el fondo va más tenue para que se lea lo de arriba
            over = any(isinstance(ly, QgsVectorLayer) and ly not in polygons for ly in visible)
            worded = False
            for ly in visible:
                if isinstance(ly, QgsVectorLayer) and ly.renderer() is not None:
                    clone = ly.clone()
                    touched = False
                    if st.get("words") and ART.words(clone, st, k, map_crs, denominator):
                        worded = True
                        data = QgsMapLayerStyle()
                        data.readFromLayer(clone)
                        overrides[ly.id()] = data.xmlData()
                        changed.append(ly.name())
                        continue
                    if ly.id() in special:
                        if SYM.dress(clone, special[ly.id()], st, k, _is_default(ly, wada_text is not None), wada_text is not None):
                            flat[ly.id()] = None
                        else:
                            sample = SYM.legend_sample(clone, special[ly.id()], k)
                            if sample is not None:
                                flat[ly.id()] = sample
                            _tidy_classes(clone, st, lang, k, chars, False)
                        changed.append(ly.name())
                        touched = True
                    elif not keep_colors and _is_default(ly, wada_text is not None):
                        index = polygons.index(ly) if ly in polygons else 0
                        clone.setRenderer(QgsSingleSymbolRenderer(
                            _design_symbol(ly, st, key, index, k, ly in polygons[:1], over)))
                        changed.append(ly.name())
                        touched = True
                    else:
                        touched = _tidy_classes(clone, st, lang, k, chars, not keep_colors)
                        if not keep_colors and st.get("recolor") and FX.recolor(
                                clone.renderer(), st, key, ly.geometryType(), k, max(ly.featureCount(), 0)):
                            changed.append(ly.name())
                            touched = True
                    if size_by and ly.geometryType() == QgsWkbTypes.PointGeometry:
                        touched = FX.size_by(clone, size_by, k) or touched
                    if st.get("art") in S.RELIEF and ly in polygons and ly.id() not in special and clone.renderer().type() in (
                            "graduatedSymbol", "categorizedSymbol") and not keep_colors:
                        clone.setBlendMode(FX.blend_mode("Multiply"))       # el tema tiñe el relieve en vez de taparlo
                        clone.setOpacity(0.72)
                        touched = True
                    if st.get("effect") == "paper" and ly in polygons and ly.id() not in special and not keep_colors:
                        FX.paper_effect(clone.renderer(), k)
                        touched = True
                    if labels:
                        point = ly.geometryType() == QgsWkbTypes.PointGeometry
                        if point or (ly in polygons and ly is polygons[0] and not has_points):
                            touched = _add_labels(clone, st, k, not point) or touched
                elif isinstance(ly, QgsRasterLayer) and not keep_colors and ly.bandCount() == 1 and \
                        ly.renderer() is not None and ly.renderer().type() == "singlebandgray" and \
                        S.is_elevation(ly.name()) and not _is_basemap(ly):
                    clone = ly.clone()
                    touched = _hypsometric(clone, st, "m", lang)
                    if not touched or st.get("art") in S.RELIEF:
                        found_shades = []
                    elif st.get("effect") == "swiss":
                        found_shades = FX.swiss_layers(ly, denominator, _z_factor(ly, denominator))
                    else:
                        found_shades = [_shade_layer(ly, denominator, dark)]
                    for shade in [x for x in found_shades if x is not None]:
                        project.addMapLayer(shade, False)
                        private.append(shade)
                        shades.setdefault(ly.id(), []).append(shade)
                    changed.append(ly.name())
                else:
                    continue
                if touched:
                    data = QgsMapLayerStyle()
                    data.readFromLayer(clone)
                    overrides[ly.id()] = data.xmlData()
            if st.get("words") and not worded:
                raise ToolError("Para el mapa tipográfico hace falta una capa con nombres (un campo como nombre, name o nomgeo). "
                                "Carga calles, ríos o municipios con sus nombres y te lo hago.")
            stack = []
            for ly in visible:
                stack.extend(shades.get(ly.id(), []))
                stack.append(ly)
            art, land = st.get("art"), []
            texture = S.parse_texture(texture) if texture not in (None, "") else st.get("texture")
            if art or view or texture or place is not None:
                cv = ART.Canvas(mp, b["map"], name)
            context = (view or denominator >= CONTEXT_FROM) and not any(_is_basemap(ly) for ly in visible)
            if context:
                land = _context_layers(st, k)
                private.extend(land)
                if view:                    # a esta escala los estados sólo ensucian
                    land = [ly for ly in land if "estados" not in ly.name()] or land
                if view == "globo":
                    land = ART.visible_world(land, map_crs, cv, add_private)
                if view in ("globo", "mundo"):      # el mar termina en la orilla del planeta
                    for ly in land:
                        ly.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({
                            "color": st["land"], "outline_color": st["land_line"], "outline_width": "%g" % (0.16 * k)})))
                    land.append(ART.ocean(cv, map_crs, view, st["water"], add_private))
                if art in S.RELIEF:         # el relieve trae su mar y su costa: de los países sólo hacen falta los límites
                    for ly in land:
                        ly.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({
                            "style": "no", "outline_color": FX._rgba(st["land_line"], 170 if "estados" not in ly.name() else 90),
                            "outline_width": "%g" % ((0.25 if "estados" not in ly.name() else 0.12) * k)})))
                context = bool(land)
            if art:
                stack, result = ART.compose(qtools, cv, stack, overrides, visible, land, st, key, k, add_private, bool(oblique),
                                            view in ("globo", "mundo"))
                extra_credits = result.credits
                if result.terrain is not None and "legend" in b:
                    _hypsometric(result.terrain, st, "m", lang)
            else:
                stack.extend(land)
            if view == "globo":
                floats = [ly for ly in stack if isinstance(ly, QgsVectorLayer) and ly.geometryType() != QgsWkbTypes.PolygonGeometry]
                stack = floats + [ART.globe_shade(cv, ART.EARTH, add_private, dark)] + [ly for ly in stack if ly not in floats]
            if result.factor:               # vista oblicua: los puntos y los nombres suben con su terreno
                for ly in visible:
                    if isinstance(ly, QgsVectorLayer) and ly.geometryType() == QgsWkbTypes.PointGeometry:
                        overrides[ly.id()] = FX.lifted_style(ly, overrides.get(ly.id()), result)
            if place is not None:
                veil = FX.spotlight(place[0], pcrs, place[1], st, k, dark, effect, cv.folder)
                for ly in veil:
                    add_private(ly)
                if effect in ("desenfoque", "gris"):
                    veil[-1] = ART.surroundings(cv, stack, overrides, veil[-1], effect, st["water"] if context and view not in ("globo", "mundo") else st["map"], dark,
                                                add_private)
                stack = veil + stack
            mp.setBackgroundColor(QColor(st["map"] if view in ("globo", "mundo") or not context else st["water"]))
            mp.setLayers(stack)
            mp.setKeepLayerSet(True)
            if overrides:
                mp.setLayerStyleOverrides(overrides)
                mp.setKeepLayerStyles(True)
            if key == "atlas":
                _frame(mp, st["ink"], 0.25 * k)
                g = 1.3 * k
                x, y, w, h = b["map"]
                from qgis.core import QgsLayoutItemShape
                outer = QgsLayoutItemShape(lay)
                outer.setShapeType(getattr(QgsLayoutItemShape, "Shape", QgsLayoutItemShape).Rectangle)
                outer.setSymbol(QgsFillSymbol.createSimple({"style": "no", "outline_color": st["ink"],
                                                            "outline_width": "%g" % (0.6 * k)}))
                outer.setId("Marco")
                _place(outer, (x - g, y - g, w + 2 * g, h + 2 * g))
                lay.addLayoutItem(outer)
            elif st.get("grid"):
                _frame(mp, st["ink"], 0.25 * k)
                FX.graticule(mp, st, k)
            else:
                _frame(mp, st["rule"], 0.2 * k)
            # ---- barras por año, al pie del mapa
            period = None
            if timeline not in (None, "", False):
                wanted_field = timeline
                for ly in visible:
                    if not isinstance(ly, QgsVectorLayer):
                        continue
                    found_field = ART.time_field(ly, wanted_field)
                    if found_field:
                        x, y, w, h = b["map"]
                        tall = min(17.0 * k, h * .16)
                        _block(lay, (x + .2 * k, y + h - tall - 11.5 * k, w - .4 * k, tall + 11.3 * k), FX._rgba(st["page"], 205), "Fondo del tiempo")
                        period = ART.time_chart(lay, ly, found_field, (x + 5 * k, y + h - tall - 5.5 * k, w - 10 * k, tall), st, k)
                    if period:
                        break
                if not period:
                    result.notes.append(tr("No encontré un campo de fecha con varios años para las barras de tiempo."))
            # ---- título
            _block(lay, b["accent"], st["accent"], "Detalle")
            tx, ty, tw, th = b["title"]
            if st["title"] == "serif":      # la letra con serifa trae más aire arriba
                ty, th = ty - 0.1 * points * 0.3528 * 2.2, th + 3.0 * k
            _text(lay, title.upper() if st.get("caps") and lines == 1 else title, (tx, ty, tw, th), text_format(points, st["ink"], "Bold" if st["title"] == "sans" else
                                                      "DemiBold", st["title"]), "Título")
            if subtitle:
                sub = b["subtitle"]
                _text(lay, subtitle, (sub[0], sub[1] + (1.3 * k if st["title"] == "serif" else 0.0), sub[2], sub[3]),
                      text_format(11 * k, st["muted"]), "Subtítulo")
            # ---- simbología
            listed = [ly for ly in visible if not _is_basemap(ly) and ly not in result.hidden and
                      not (st.get("words") and ly.id() in overrides)]
            if result.terrain is not None and art not in ("plumilla", "fantasia", "crestas"):
                listed.append(result.terrain)
            fits = True
            box = b["legend"]
            crossed = FX.bivariate_layer(listed)
            if crossed is not None:
                data = QgsMapLayerStyle(overrides.get(crossed.id(), ""))
                drawn = crossed.clone()
                if overrides.get(crossed.id()):
                    data.writeToLayer(drawn)
                used = FX.bivariate_legend(lay, box, drawn.renderer(), st, k, lang) + 4.0 * k
                listed = [ly for ly in listed if ly is not crossed]
                box = (box[0], box[1] + used, box[2], max(box[3] - used, 8.0 * k))
            legend = None
            if listed:
                legend, fits = _build_legend(lay, mp, listed, box, st, k, lang, t["legend"], b["side"], flat)
                if view == "globo":         # el filtro por mapa no entiende la proyección del globo y la dejaría vacía
                    legend.setLegendFilterByMapEnabled(False)
            if (st.get("ranking") if ranking is None else ranking) and not screen_small and fits:
                for ly in listed:
                    if ly not in polygons:
                        continue
                    drawn = ly.clone()
                    if overrides.get(ly.id()):
                        QgsMapLayerStyle(overrides[ly.id()]).writeToLayer(drawn)
                    top = FX.top_values(drawn)
                    if not top:
                        continue
                    used = legend.sizeWithUnits()
                    if b["side"] == "right":
                        free = (box[0], box[1] + used.height() + 6.0 * k, box[2], box[3] - used.height() - 6.0 * k)
                    else:
                        free = (box[0] + used.width() + 8.0 * k, box[1], box[2] - used.width() - 8.0 * k, box[3])
                    if free[2] >= 34.0 * k and free[3] >= 30.0 * k:
                        attr = drawn.renderer().classAttribute()
                        alias = drawn.attributeAlias(drawn.fields().indexOf(attr)) if \
                            drawn.fields().indexOf(attr) >= 0 else ""
                        unit = " %" if "%" in alias or attr.upper().startswith("PCT") else ""
                        FX.ranking(lay, free, top, st, k, lang, unit)
                    break
            # ---- ubicación
            if world_ok:
                world = _world_layers(qtools, lang)
                private.extend(world)
                if world:
                    for ly in world:
                        states = "estados" in ly.name()
                        ly.renderer().setSymbol(QgsFillSymbol.createSimple({
                            "color": st["land"] if not dark else _lighter(st["land"]), "style": "no" if states else "solid",
                            "outline_color": st["land_line"], "outline_width": "%g" % ((0.05 if states else 0.12) * k)}))
                    ins = QgsLayoutItemMap(lay)
                    ins.setId("Localización")
                    lay.addLayoutItem(ins)
                    _place(ins, b["inset"])
                    country = _country_extent(world, center)
                    main = QgsCoordinateTransform(map_crs, wgs, project).transformBoundingBox(mp.extent())
                    crs, ext = globe_view(_to_tuple(main), _to_tuple(country) if country is not None else None)
                    ins.setCrs(crs)
                    ins.setLayers(world if country is not None and main.width() < 12 else world[1:])
                    ins.setKeepLayerSet(True)
                    ins.setExtent(ext)          # en QGIS 3.28 zoomToExtent sin una extensión previa deja el recuadro en blanco
                    _place(ins, b["inset"])
                    ins.zoomToExtent(ext)
                    ins.setBackgroundColor(QColor(st["water"]))
                    _frame(ins, st["rule"] if key != "atlas" else st["ink"], 0.2 * k)
                    ov = ins.overview()
                    ov.setLinkedMap(mp)
                    fill = QColor(st["accent"])
                    ov.setFrameSymbol(QgsFillSymbol.createSimple({
                        "color": "%d,%d,%d,60" % (fill.red(), fill.green(), fill.blue()), "outline_color": st["accent"],
                        "outline_width": "%g" % (0.5 * k)}))
            # ---- escala gráfica y numérica
            if not view:                    # en una vista del planeta la escala y el norte cambian en cada punto
                sx, sy, sw, sh = b["scale"]
                seg = norma.bar_segment(sw * 0.78 / 1000.0 * mp.scale(), 2)
                km = seg >= 1000
                bar = QgsLayoutItemScaleBar(lay)
                bar.setId("Escala gráfica")
                bar.setStyle("Single Box")
                bar.setLinkedMap(mp)
                style_scalebar(bar, st, k, km)
                bar.setNumberOfSegmentsLeft(0)
                bar.setNumberOfSegments(2)
                bar.setUnitsPerSegment(seg / 1000.0 if km else seg)
                lay.addLayoutItem(bar)
                bar.attemptMove(QgsLayoutPoint(sx, sy + 5.4 * k, _mm()))
                bar.update()
                sep = "," if lang == "en" else "\u202f"
                expr = ("[%% '%s' || replace(format_number(round(map_get(item_variables('Mapa'), 'map_scale')), 0), "
                        "',', '%s') %%]" % (t["scale"].replace("%s", "").replace("'", "''"), sep))
                _text(lay, expr, (sx, sy, sw, 5.0 * k), text_format(8.2 * k, st["ink"], "DemiBold"), "Escala numérica")
                # ---- norte
                north = north_arrow(lay, mp, *(st.get("north_map") or st["north"]))
                _place(north, b["north"])
                lay.addLayoutItem(north)
            # ---- pie: fuente a la izquierda, autor, proyección y fecha a la derecha
            rx, ry, rw, _rh = b["rule"]
            _block(lay, (rx, ry, rw, 0.2 * k), st["rule"], "Filete")
            info = [{"name": ly.name(), "source": ly.source(), "provider": ly.providerType()} for ly in visible]
            try:
                from ..core import settings
                folder = settings.download_dir()
            except Exception:  # noqa: BLE001
                folder = None
            given = (source or "").strip() or old.get("source") or ""
            found = [given] if given else R.guess_sources(info, folder)
            found = found + [c for c in extra_credits if c not in found]
            foot = text_format((6.8 if not screen else 6.2) * k, st["muted"])
            _text(lay, t["source"] % ("; ".join(found) if found else t["own"]), b["source"], foot, "Fuente")
            if texture and cv is not None:
                ART.page_texture(lay, cv, pw, ph, texture)
            made = [author] if author else []
            if not screen:
                zone = norma.utm_zone(center.x(), center.y())
                made.append(norma.utm_label(zone[0], zone[1], lang) if map_crs.authid() == "EPSG:%d" % zone[2]
                            else map_crs.authid() or "")
            made.append(norma.date_text(None, lang))
            _text(lay, " · ".join(x for x in made if x), b["made"], foot, "Créditos", right=True)
        except Exception:
            for ly in private:
                if project.mapLayer(ly.id()) is not None:
                    project.removeMapLayer(ly.id())
            raise
        import json
        lay.setCustomProperty("owen_design", json.dumps(
            {k2: v for k2, v in (("style", key), ("size", size), ("orientation", orientation), ("focus", focus),
                                 ("ranking", ranking), ("palette", palette or None), ("inset", None if inset else False),
                                 ("labels", None if labels else False), ("keep_colors", keep_colors or None),
                                 ("focus_effect", effect), ("texture", texture if texture != st.get("texture") else None),
                                 ("view", view), ("oblique", oblique or None), ("timeline", timeline or None), ("size_by", size_by),
                                 ("symbols", symbols or None))
             if v is not None}))
        previous = None
        if replace:                         # el anterior se guarda para deshacer
            previous = _keep_layout(base)
            _manager().removeLayout(base)
        _manager().addLayout(lay)
        _LAST_CREATED[0] = name
        ids = [ly.id() for ly in private]

        def undo(lay=lay, ids=ids):
            _manager().removeLayout(lay)
            if previous is not None:
                previous()
            for lid in ids:
                if QgsProject.instance().mapLayer(lid) is not None:
                    QgsProject.instance().removeMapLayer(lid)

        qtools._push_undo("mapa '%s'" % name, undo)
        try:
            if not QUIET[0]:
                qtools.iface.openLayoutDesigner(lay)
        except Exception:  # noqa: BLE001
            pass
        shown = {"cuadrado": "cuadrado para redes", "historia": "vertical para historias",
                 "presentacion": "16:9 para presentación"}.get(paper) or "%s %s" % (paper, orient)
        msg = "Hice el mapa '%s' con estilo %s (%s, escala 1:%s)." % (name, key, shown,
                                                                      norma.group_thousands(mp.scale(), lang))
        if base is not None and not replace:
            msg += " Tu layout '%s' quedó como estaba." % base.name()
        for note in result.notes:
            msg += " " + note
        if wada_text:
            msg += " Colores de Sanzo Wada, combinación %s." % wada_text
        if changed:
            msg += " Puse colores nuevos sólo dentro de este mapa a: %s." % ", ".join(changed[:6])
        if not fits:
            msg += " La simbología tiene demasiadas clases y no cabe completa: agrupa clases o usa una hoja más grande."
        if not found:
            msg += " No reconocí la fuente de las capas: escríbela abajo a la izquierda."
        return {"message": msg, "layout": name, "style": key, "scale": mp.scale()}

    return reg


def style_scalebar(bar, st, k, km=True):
    """Barra de escala delgada con la letra y los colores del mapa."""
    try:
        from qgis.core import Qgis
        bar.setUnits(Qgis.DistanceUnit.Kilometers if km else Qgis.DistanceUnit.Meters)
    except (ImportError, AttributeError):
        from qgis.core import QgsUnitTypes
        bar.setUnits(QgsUnitTypes.DistanceKilometers if km else QgsUnitTypes.DistanceMeters)
    bar.setUnitLabel(" km" if km else " m")
    bar.setHeight(1.3 * k)
    bar.setLabelBarSpace(1.0 * k)
    bar.setBoxContentSpace(0)
    bar.setTextFormat(text_format(7.2 * k, st["ink"]))
    if _lang() != "en":
        from qgis.core import QgsBasicNumericFormat
        fmt = QgsBasicNumericFormat()
        fmt.setThousandsSeparator("\u202f")
        bar.setNumericFormat(fmt)
    try:
        bar.setFillSymbol(QgsFillSymbol.createSimple({"color": st["ink"], "outline_style": "no"}))
        bar.setAlternateFillSymbol(QgsFillSymbol.createSimple({"color": st["north"][1], "outline_style": "no"}))
        bar.setLineSymbol(QgsLineSymbol.createSimple({"color": st["ink"], "width": "0", "line_style": "no"}))
    except AttributeError:
        bar.setFillColor(QColor(st["ink"]))
        bar.setFillColor2(QColor(st["north"][1]))
        bar.setLineWidth(0)
