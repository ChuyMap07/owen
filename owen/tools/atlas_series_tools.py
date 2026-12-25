"""Mapas en serie y dashboards con el atlas de QGIS (2.56.0).

- `create_atlas`: un mapa por cada entidad de una capa (municipios, cuencas, escuelas, tramos…) o por cada hoja de una
  cuadrícula, con el diseño de `design_map`: título de cada página, entidad resaltada, escala redonda propia y ubicación.
- `create_dashboard`: tablero con cifras, mapa, gráficas y tablas. Con polígonos es un atlas (una página por entidad y todo
  cambia con ella); con puntos o líneas, una hoja con el resumen de la capa.
- `export_atlas`: todas las páginas a un PDF o a un archivo por página, con progreso y botón Detener.

Las gráficas son expresiones (ver core/atlas_series.py): no dejan archivos sueltos y leen los datos de la capa. Lo que sale
de cruzar capas (puntos o kilómetros dentro de cada entidad) se cuenta una vez y se guarda en variables del layout.
"""

import json
import math
import os
import re

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsExpressionContextUtils,
    QgsFeature,
    QgsFeatureRequest,
    QgsFillSymbol,
    QgsGeometry,
    QgsLayoutExporter,
    QgsLayoutItemLabel,
    QgsLayoutItemMap,
    QgsLayoutItemPicture,
    QgsLayoutItemScaleBar,
    QgsLayoutMeasurement,
    QgsLayoutObject,
    QgsLineSymbol,
    QgsMapLayerStyle,
    QgsMarkerSymbol,
    QgsProject,
    QgsProperty,
    QgsRectangle,
    QgsSingleSymbolRenderer,
    QgsSpatialIndex,
    QgsSymbolLayer,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt.QtGui import QColor, QFontMetricsF

from ..core import atlas_series as A
from ..core import map_review as R
from ..core import map_style as S
from ..core import norma, wada
from ..core.i18n import tr
from ..core.text import normalize
from . import background
from . import map_design_tools as D
from . import map_effects as FX
from .layout_tools import _LAST_CREATED, _items, _manager, _mm, layout_names, resolve_layout
from .normed_layout_tools import INSET_TAG, _enum, _lang, _place
from .registry import RISK_EDIT, Param, ToolError

DESIGN = "owen_design"
MANY = 60                       # desde aquí se avisa cuántas páginas son
SERIES_LIGHT = ("#f47230", "#257de0", "#f2a600", "#6a4ce2", "#9aa5a8")
SERIES_DARK = ("#e76624", "#338ced", "#d28e05", "#9887ef", "#7d8b90")
_CATEGORY = ("tipo", "clase", "categoria", "category", "class", "type", "uso", "nivel", "estatus", "status", "estado", "grupo", "sector")


# ------------------------------------------------------------------------------------------------- ayudas de QGIS
def _prop(name, group="DataDefinedProperty"):
    value = getattr(QgsLayoutObject, name, None)
    return value if value is not None else getattr(getattr(QgsLayoutObject, group), name)


def _define(item, name, expression):
    item.dataDefinedProperties().setProperty(_prop(name), QgsProperty.fromExpression(expression))


def _crs_text(crs):
    """SRC como texto para transform(); None si es uno propio sin clave."""
    return A.s(crs.authid()) if crs.authid() else None


def _is_null(value):
    return value is None or str(value) in ("", "NULL") or (isinstance(value, float) and value != value)


def _number(value):
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _field_info(lyr):
    out = []
    for i, f in enumerate(lyr.fields()):
        alias = lyr.attributeAlias(i)
        out.append((f.name(), alias or "", bool(f.isNumeric())))
    return out


def label_of(lyr, field):
    """Nombre legible de un campo: su alias, el del Censo de INEGI o el nombre arreglado."""
    i = lyr.fields().indexOf(field)
    alias = lyr.attributeAlias(i) if i >= 0 else ""
    if alias:
        return alias
    from ..core import censo
    known = censo.LABEL.get(field.upper())
    if known:
        return known
    if field.upper().startswith("PCT_") and censo.LABEL.get(field[4:].upper()):
        return "% " + censo.LABEL[field[4:].upper()]
    return {"DENS": "Densidad (hab/km²)", "AREA_KM2": "Superficie (km²)"}.get(field.upper()) or \
        re.sub(r"^Pob(?= \d|$)", {"en": "Population", "pt": "População", "fr": "Population"}.get(_lang(), "Población"), R.pretty_name(field))


def _find_field(lyr, name):
    """Campo por nombre, alias o parecido claro; ToolError con la lista si no está."""
    names = [f.name() for f in lyr.fields()]
    if name in names:
        return name
    n = normalize(str(name))
    for f in names:
        if normalize(f) == n or normalize(label_of(lyr, f)) == n:
            return f
    hits = [f for f in names if len(n) >= 3 and (n in normalize(f) or n in normalize(label_of(lyr, f)))]
    if len(hits) > 1:               # «población» con varias: la que es sólo eso
        exact = [f for f in hits if normalize(label_of(lyr, f)).startswith(n)]
        hits = exact[:1] or hits
    if hits:
        return hits[0]
    raise ToolError("'%s' no tiene el campo '%s'. Campos: %s." % (lyr.name(), name, ", ".join(names)))


def _name_field(lyr):
    found = D._name_field(lyr)
    if found:
        return found
    texts = [f.name() for f in lyr.fields() if not f.isNumeric()]
    for f in texts:
        if any(w in normalize(f) for w in ("clave", "cve", "codigo", "hoja", "carta", "id")):
            return f
    return texts[0] if texts else None


def _values(lyr, field, request=None):
    """{id: número} de un campo numérico."""
    req = request or QgsFeatureRequest()
    req.setFlags(_enum(QgsFeatureRequest, "Flag", "NoGeometry"))
    req.setSubsetOfAttributes([field], lyr.fields())
    i = lyr.fields().indexOf(field)
    return {f.id(): _number(f.attribute(i)) for f in lyr.getFeatures(req)}


def _texts(lyr, field):
    req = QgsFeatureRequest()
    req.setFlags(_enum(QgsFeatureRequest, "Flag", "NoGeometry"))
    req.setSubsetOfAttributes([field], lyr.fields())
    i = lyr.fields().indexOf(field)
    return {f.id(): ("" if _is_null(f.attribute(i)) else str(f.attribute(i))) for f in lyr.getFeatures(req)}


def _size_expression(lyr):
    """Superficie (proyección de áreas iguales) o longitud de cada entidad, como expresión."""
    if lyr.geometryType() != QgsWkbTypes.PolygonGeometry:
        return "length($geometry)"
    src = _crs_text(lyr.crs())
    return "area(transform($geometry, %s, 'EPSG:6933'))" % src if src else "area($geometry)"


def _measure(lyr, expression):
    from qgis.core import QgsExpression, QgsExpressionContext
    e, ctx, out = QgsExpression(expression), QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(lyr)), {}
    for f in lyr.getFeatures():
        ctx.setFeature(f)
        v = e.evaluate(ctx)
        out[f.id()] = None if _is_null(v) else float(v)
    return out


def page_filter(lyr, name_field, names=None, top=None, by=None, where=None):
    """(expresión que elige las páginas, campo por el que se ordenan de mayor a menor o None)."""
    parts, order = [], None
    if where:
        from qgis.core import QgsExpression
        e = QgsExpression(where)
        if e.hasParserError():
            raise ToolError("No entendí el filtro «%s»: %s" % (where, e.parserErrorString()))
        parts.append("(%s)" % where)
    if names:
        if not name_field:
            raise ToolError("'%s' no tiene un campo con nombres para elegir las páginas." % lyr.name())
        have = sorted({v for v in _texts(lyr, name_field).values() if v})
        found, missing = A.match_names(names, have)
        if missing:
            from ..core.text import rank_candidates
            near = [x[0] for x in rank_candidates(missing[0], have, threshold=0.6, limit=3)]
            raise ToolError("No encontré en '%s': %s.%s" % (lyr.name(), ", ".join(missing),
                                                             " ¿Será %s?" % " o ".join(near) if near else ""))
        parts.append("%s IN (%s)" % (A.q(name_field), ", ".join(A.s(x) for x in found)))
    down = str(by or "").startswith("-")          # «-POBTOT»: de menor a mayor (los menos poblados)
    size = normalize(str(by or "")).lstrip("-") in ("$area", "$length", "area", "superficie", "longitud", "tamano")
    if size and not any(normalize(f.name()) == normalize(by).lstrip("-") for f in lyr.fields()):
        size = _size_expression(lyr)              # «los más grandes»: por su geometría, aunque no haya un campo
        order = size
    elif by:
        size = None
        order = _find_field(lyr, str(by).lstrip("-"))
    if top:
        if not order:
            order = next(iter(A.numeric_fields(_field_info(lyr))), None)
        if not order:
            raise ToolError("¿Por qué dato elijo los %d primeros? '%s' no tiene campos numéricos." % (int(top), lyr.name()))
        vals = sorted((v for v in (_measure(lyr, size) if size else _values(lyr, order)).values() if v is not None), reverse=not down)
        if not vals:
            raise ToolError("El campo '%s' no tiene números en '%s'." % (order, lyr.name()))
        parts.append("%s %s %r" % (size or A.q(order), "<=" if down else ">=", vals[min(int(top), len(vals)) - 1]))
    return " AND ".join(parts), ("-" + order) if order and down else order


def _pages(lyr, expression):
    """Entidades que tendrán página (sin las que no tienen geometría)."""
    req = QgsFeatureRequest()
    if expression:
        req.setFilterExpression(expression)
    return [f for f in lyr.getFeatures(req) if f.hasGeometry() and not f.geometry().isEmpty()]


def _setup_atlas(lay, cov, name_field, expression, order):
    atlas = lay.atlas()
    atlas.setCoverageLayer(cov)
    atlas.setEnabled(True)
    atlas.setHideCoverage(False)
    if name_field:
        atlas.setPageNameExpression(A.q(name_field))
        atlas.setFilenameExpression(A.q(name_field))
    down = (order or "").startswith("-")
    key = (order or "").lstrip("-") or name_field
    if key:
        atlas.setSortFeatures(True)
        atlas.setSortExpression(A.q(key) if cov.fields().lookupField(key) >= 0 else key)
        atlas.setSortAscending(not order or down)
    atlas.setFilterFeatures(bool(expression))
    if expression:
        atlas.setFilterExpression(expression)
    return atlas.updateFeatures()


def _preview(qtools, lay):
    """Abre el diseñador con la vista previa del atlas encendida, para que se vea la primera página y no los códigos."""
    try:
        lay.atlas().beginRender()
        lay.atlas().first()
    except Exception:  # noqa: BLE001
        pass
    try:
        designer = qtools.iface.openLayoutDesigner(lay)
        designer.setAtlasPreviewEnabled(True)
    except Exception:  # noqa: BLE001 - QGIS viejo o sin ventana: se enciende a mano en el menú Atlas
        pass


# ------------------------------------------------------------------------------------------------- resaltar la entidad
def highlight_layers(cov, st, k, dark, only=False):
    """Capas privadas que siguen a la página del atlas: un velo sobre lo demás y un borde en la entidad."""
    from qgis.core import QgsInvertedPolygonRenderer, QgsRuleBasedRenderer
    here = "$id = @atlas_featureid"
    out = []

    def rule(symbol):
        root = QgsRuleBasedRenderer.Rule(None)
        root.appendChild(QgsRuleBasedRenderer.Rule(symbol, 0, 0, here))
        return QgsRuleBasedRenderer(root)

    def private(name, renderer):
        lyr = cov.clone()
        lyr.setName("%s - %s" % (name, cov.name()))
        lyr.setLabelsEnabled(False)
        lyr.setDiagramRenderer(None) if lyr.diagramRenderer() is not None else None
        lyr.setOpacity(1.0)
        lyr.setCustomProperty(INSET_TAG, True)
        lyr.setRenderer(renderer)
        out.append(lyr)
    geom = cov.geometryType()
    if geom == QgsWkbTypes.PolygonGeometry:
        symbol = None
        for width, alpha in ((2.2, 26), (1.3, 55), (0.5, 255)):
            part = QgsFillSymbol.createSimple({"style": "no", "outline_color": FX._rgba(st["accent"], alpha),
                                               "outline_width": "%g" % (width * k), "joinstyle": "round"})
            if symbol is None:
                symbol = part
            else:
                symbol.appendSymbolLayer(part.takeSymbolLayer(0))
        private("Borde", rule(symbol))
        alpha = 255 if only else 150 if dark else 160
        private("Enfoque", QgsInvertedPolygonRenderer(rule(QgsFillSymbol.createSimple(
            {"color": FX._rgba(st["page"], alpha), "outline_style": "no"}))))
    elif geom == QgsWkbTypes.LineGeometry:
        symbol = QgsLineSymbol.createSimple({"color": FX._rgba(st["accent"], 70), "width": "%g" % (2.6 * k), "capstyle": "round",
                                             "joinstyle": "round"})
        symbol.appendSymbolLayer(QgsLineSymbol.createSimple({"color": st["accent"], "width": "%g" % (1.0 * k),
                                                             "capstyle": "round", "joinstyle": "round"}).takeSymbolLayer(0))
        private("Enfoque", rule(symbol))
    else:
        symbol = QgsMarkerSymbol.createSimple({"name": "circle", "color": FX._rgba(st["accent"], 60), "size": "%g" % (9 * k),
                                               "outline_color": st["accent"], "outline_width": "%g" % (0.6 * k)})
        symbol.appendSymbolLayer(QgsMarkerSymbol.createSimple({"name": "circle", "color": st["accent"], "size": "%g" % (2.8 * k),
                                                               "outline_color": st["halo"], "outline_width": "%g" % (0.4 * k)})
                                 .takeSymbolLayer(0))
        private("Enfoque", rule(symbol))
    return out


def _locator_layer(cov, st, k, page_size=0.0):
    """Toda la capa en tono suave con la entidad de la página en el color del mapa."""
    lyr = cov.clone()
    lyr.setName("Ubicación - %s" % cov.name())
    lyr.setLabelsEnabled(False)
    lyr.setCustomProperty(INSET_TAG, True)
    here = "$id = @atlas_featureid"
    geom = cov.geometryType()
    if geom == QgsWkbTypes.PolygonGeometry:
        width = 0.12 if cov.featureCount() <= 300 else 0.04
        sym = QgsFillSymbol.createSimple({"color": st["land"], "outline_color": st["muted"], "outline_width": "%g" % (width * k)})
        prop, on, off = "FillColor", st["accent"], st["land"]
    elif geom == QgsWkbTypes.LineGeometry:
        sym = QgsLineSymbol.createSimple({"color": st["muted"], "width": "%g" % (0.4 * k), "capstyle": "round"})
        prop, on, off = "StrokeColor", st["accent"], st["muted"]
    else:
        sym = QgsMarkerSymbol.createSimple({"name": "circle", "color": st["muted"], "size": "%g" % (1.4 * k), "outline_style": "no"})
        prop, on, off = "FillColor", st["accent"], st["muted"]
    group = getattr(QgsSymbolLayer, "Property", QgsSymbolLayer)
    key = getattr(group, prop, None)
    if key is None:
        key = getattr(QgsSymbolLayer, "Property" + prop)
    sym.symbolLayer(0).setDataDefinedProperty(key, QgsProperty.fromExpression("if(%s, %s, %s)" % (here, A.s(on), A.s(off))))
    lyr.setRenderer(QgsSingleSymbolRenderer(sym))
    return lyr


# ------------------------------------------------------------------------------------------------- el mapa del atlas
def _drive_map(mp, cov, pages, scale=None, same_scale=False, wide=False):
    """El mapa sigue a cada página con una escala redonda (la misma en todas si se pide)."""
    mp.setAtlasDriven(True)
    mp.setAtlasScalingMode(_enum(QgsLayoutItemMap, "AtlasScalingMode", "Auto"))
    mp.setAtlasMargin(0.10)
    size = mp.sizeWithUnits()
    src = _crs_text(cov.crs())
    target = _crs_text(mp.crs())
    if wide and src:
        target = A.page_crs_expression(src)
        _define(mp, "MapCrs", target)
    points = cov.geometryType() == QgsWkbTypes.PointGeometry
    minimum = 500
    if points:                          # un punto no tiene tamaño: lo que mide el espacio entre ellos
        box = _to(cov.extent(), cov.crs(), mp.crs())
        spacing = math.sqrt(max(box.width(), 1.0) * max(box.height(), 1.0) / max(cov.featureCount(), 1))
        minimum = S.fine_scale(min(max(spacing * 2.0 * 1000.0 / size.width(), 5000.0), 500000.0)) if len(pages) > 1 else 10000
    if scale:
        _define(mp, "MapScale", repr(float(scale)))
    elif same_scale and not points:
        need = 0.0
        tx = QgsCoordinateTransform(cov.crs(), mp.crs(), QgsProject.instance())
        for f in pages:
            b = tx.transformBoundingBox(f.geometry().boundingBox())
            need = max(need, b.width() / size.width(), b.height() / size.height())
        _define(mp, "MapScale", repr(float(S.fine_scale(need * 1000.0 * 1.12))))
    elif points:
        _define(mp, "MapScale", repr(float(minimum)))
    elif src and target:
        geometry = None
        if cov.geometryType() == QgsWkbTypes.PolygonGeometry and any(A.far_parts(_parts(f.geometry())) for f in pages):
            geometry = A.frame_geometry(src, target)
            for edge, side in (("MapXMin", "x_min"), ("MapYMin", "y_min"), ("MapXMax", "x_max"), ("MapYMax", "y_max")):
                _define(mp, edge, "%s(%s)" % (side, geometry))
        _define(mp, "MapScale", A.scale_expression(size.width(), size.height(), src, target, minimum, geometry=geometry))


def _parts(geometry):
    out = []
    if geometry.isMultipart():
        for part in geometry.asGeometryCollection():
            b = part.boundingBox()
            out.append((part.area(), (b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum())))
    return out


def _to(rect, source, target):
    return QgsCoordinateTransform(source, target, QgsProject.instance()).transformBoundingBox(rect)


def _fit_scalebar(lay, width, height=1.3):
    """La barra cambia sus números en cada página para no salirse de su lugar."""
    for bar in _items(lay):
        if isinstance(bar, QgsLayoutItemScaleBar):
            bar.setSegmentSizeMode(_mode(QgsLayoutItemScaleBar))
            bar.setMinimumBarWidth(width * 0.3)     # de 0.3 a 0.8 siempre cabe un 1, 2 o 5 seguido de ceros
            bar.setMaximumBarWidth(width * 0.8)
            # con dos tramos desiguales («0 0.38 0.75») cuesta leerla: uno solo siempre da un número redondo
            bar.setNumberOfSegments(1)
            mp = bar.linkedMap()
            prop = _property(mp, "MapScale") if mp is not None else None
            meters = {"km": 1000.0, "m": 1.0}.get(bar.unitLabel().strip())
            if prop and meters:             # QGIS acomoda también 9 o 190: con la escala de la página se calcula uno redondo
                from qgis.core import QgsScaleBarSettings
                bar.setSegmentSizeMode(_fixed_mode(QgsScaleBarSettings))
                bar.setMapUnitsPerScaleBarUnit(1.0)
                _define(bar, "ScalebarSegmentWidth", A.bar_expression(prop, width * 0.8, meters))
            bar.update()


def _property(item, key):
    """Expresión que ya manda en esa propiedad del elemento, o None."""
    prop = item.dataDefinedProperties().property(_enum(QgsLayoutObject, "DataDefinedProperty", key))
    return prop.asExpression() if prop is not None and prop.isActive() else None


def _fixed_mode(cls):
    try:
        return _enum(cls, "SegmentSizeMode", "SegmentSizeFixed")
    except AttributeError:
        from qgis.core import Qgis
        return Qgis.ScaleBarSegmentSizeMode.Fixed


def _mode(cls):
    try:
        from qgis.core import QgsScaleBarSettings
        return _enum(QgsScaleBarSettings, "SegmentSizeMode", "SegmentSizeFitWidth")
    except AttributeError:
        from qgis.core import Qgis
        return Qgis.ScaleBarSegmentSizeMode.FitWidth


def _wide(lyr):
    """¿La capa abarca más de lo que cabe en una zona UTM?"""
    box = _to(lyr.extent(), lyr.crs(), QgsCoordinateReferenceSystem("EPSG:4326"))
    return box.width() > 9


def _visible(cov, extra=()):
    """Capas del mapa en el orden del panel; la de las páginas entra aunque esté apagada, debajo de las demás."""
    from qgis.core import QgsRasterLayer
    out = []
    for node in QgsProject.instance().layerTreeRoot().findLayers():
        ly = node.layer()
        if ly is None or ly.customProperty(INSET_TAG):
            continue
        if node.isVisible() or ly in extra:
            out.append(ly)
    for ly in list(extra):
        if ly not in out:
            out.insert(0, ly)
    if cov is not None and cov not in out:
        at = next((i for i, ly in enumerate(out) if isinstance(ly, QgsRasterLayer) or D._is_basemap(ly)), len(out))
        out.insert(at if cov.geometryType() == QgsWkbTypes.PolygonGeometry else 0, cov)
    return out


def _outline_override(mp, cov, st, k):
    """Si debajo de las páginas hay otras capas (relieve, usos de suelo…), sus polígonos van sólo con contorno."""
    overrides = dict(mp.layerStyleOverrides())
    clone = cov.clone()
    if overrides.get(cov.id()):
        QgsMapLayerStyle(overrides[cov.id()]).writeToLayer(clone)
    clone.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"style": "no", "outline_color": st["ink"], "outline_width": "%g" % (0.25 * k), "joinstyle": "round"})))
    data = QgsMapLayerStyle()
    data.readFromLayer(clone)
    overrides[cov.id()] = data.xmlData()
    mp.setLayerStyleOverrides(overrides)
    mp.setKeepLayerStyles(True)


def _item(lay, name):
    return next((i for i in _items(lay) if i.id() == name), None)


def _base(qtools, args):
    """design_map sin abrir el diseñador. Devuelve (layout, función que lo deshace)."""
    D.QUIET[0] = True
    try:
        made = qtools.registry.execute("design_map", {k: v for k, v in args.items() if v is not None})
    finally:
        D.QUIET[0] = False
    _desc, undo = qtools._undo.pop()
    return _manager().layoutByName(made["layout"]), undo


def _finish(qtools, lay, name, undo, private, options, tool, old=None):
    """Nombre, opciones para rehacerlo, deshacer en un paso y abrir el diseñador."""
    previous = None
    if old is not None:
        previous = D._keep_layout(old)
        name = old.name()
        _manager().removeLayout(old)
    else:
        base, i = name, 2
        while name in layout_names() and name != lay.name():
            name, i = "%s %d" % (base, i), i + 1
    lay.setName(name)
    lay.setCustomProperty(DESIGN, json.dumps({"tool": tool, "args": {k: v for k, v in options.items() if v not in (None, [], "")}}))
    _LAST_CREATED[0] = name
    ids = [ly.id() for ly in private]

    def restore():
        undo()
        if previous is not None:
            previous()
        for lid in ids:
            if QgsProject.instance().mapLayer(lid) is not None:
                QgsProject.instance().removeMapLayer(lid)
    qtools._push_undo("layout '%s'" % name, restore)
    lay.refresh()
    return name


def stored(lay):
    """(herramienta, argumentos) con que se armó un mapa en serie o un dashboard; (None, {}) si es otro layout."""
    try:
        data = json.loads(lay.customProperty(DESIGN) or "{}")
    except (TypeError, ValueError):
        return None, {}
    return (data.get("tool"), data.get("args") or {}) if data.get("tool") else (None, {})


# ------------------------------------------------------------------------------------------------- hojas de una cuadrícula
def _grid_layer(qtools, target, mp, count=None, scale=None):
    """Capa de hojas (A1, A2, B1…) que cubre `target`, sólo las que tocan datos. Devuelve (capa, escala)."""
    crs = mp.crs()
    box = _to(target.extent(), target.crs(), crs)
    if box.isEmpty():
        raise ToolError("'%s' no tiene un área que dividir en hojas." % target.name())
    size = mp.sizeWithUnits()
    vector = isinstance(target, QgsVectorLayer)
    shapes, index = {}, QgsSpatialIndex()
    if vector:
        tx = QgsCoordinateTransform(target.crs(), crs, QgsProject.instance())
        req = QgsFeatureRequest()
        req.setNoAttributes()
        for f in target.getFeatures(req):
            if f.hasGeometry():
                g = QgsGeometry(f.geometry())
                g.transform(tx)
                f.setGeometry(g)
                shapes[f.id()] = g
                index.addFeature(f)

    def cells(width_mm):
        w = width_mm * size.width()
        out = []
        for name, r, c, (x0, y0, x1, y1) in A.grid_cells((box.xMinimum(), box.yMinimum(), box.xMaximum(), box.yMaximum()), w,
                                                          width_mm * size.height()):
            rect = QgsRectangle(x0, y0, x1, y1)
            geom = QgsGeometry.fromRect(rect)
            if not vector or any(geom.intersects(shapes[i]) for i in index.intersects(rect)):
                out.append((name, r, c, geom))
        return out
    if scale:
        per_mm = float(scale) / 1000.0
        if box.width() * box.height() / (per_mm ** 2 * size.width() * size.height()) > 2000:
            raise ToolError("A escala 1:%d saldrían miles de hojas: usa una escala más chica o una zona menor." % int(scale))
        found = cells(per_mm)
    else:                               # la escala más grande con la que salen a lo más `count` hojas
        count = max(1, min(int(count or 6), 400))
        rows, cols = A.grid_shape(count, box.width(), box.height(), size.width() / size.height())
        per_mm = max(box.width() / cols / size.width(), box.height() / rows / size.height()) * 1.002
        found = cells(per_mm)
        for step in range(1, 40):       # hojas vacías que se descartaron dejan lugar para acercarse más
            tighter = per_mm * (1.0 - 0.02 * step)
            trial = cells(tighter)
            if len(trial) > count:
                break
            found, best = trial, tighter
        else:
            step = 40
        round_up = S.fine_scale((best if step > 1 else per_mm) * 1000.0) / 1000.0
        trial = cells(round_up)         # escala redonda si no salen más hojas de las pedidas
        found = trial if len(trial) <= count else cells(per_mm)
        per_mm = round_up if len(trial) <= count else per_mm
    lyr = QgsVectorLayer("Polygon?field=hoja:string&field=fila:integer&field=columna:integer", "Hojas de %s" % target.name(),
                         "memory")
    lyr.setCrs(crs)
    feats = []
    for name, r, c, geom in found:
        f = QgsFeature(lyr.fields())
        f.setGeometry(geom)
        f.setAttributes([name, r + 1, c + 1])
        feats.append(f)
    lyr.dataProvider().addFeatures(feats)
    lyr.updateExtents()
    lyr.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
        {"style": "no", "outline_color": "#4B5A60", "outline_width": "0.3"})))
    project = QgsProject.instance()
    project.addMapLayer(lyr, False)
    node = project.layerTreeRoot().insertLayer(0, lyr)
    node.setItemVisibilityChecked(False)
    qtools.mark_result(lyr)
    try:                                # en memoria se perdería al cerrar el proyecto
        qtools.registry.execute("make_layers_permanent", {"layers": [lyr.id()]})
    except ToolError:
        pass
    return lyr, per_mm * 1000.0


# ------------------------------------------------------------------------------------------------- cruces con otras capas
def cross(pages, cov, rel, category=None, name_field=None, value_field=None, limit=12):
    """Lo que hay de `rel` dentro de cada página: {id: {"n", "km", "sum", "cat": [[nombre, n]…], "top": [[nombre, valor]…]}}."""
    tx = QgsCoordinateTransform(rel.crs(), cov.crs(), QgsProject.instance())
    lines = rel.geometryType() == QgsWkbTypes.LineGeometry
    areas = rel.geometryType() == QgsWkbTypes.PolygonGeometry
    want = [f for f in (category, name_field, value_field) if f]
    req = QgsFeatureRequest()
    if want:
        req.setSubsetOfAttributes(list(dict.fromkeys(want)), rel.fields())
    else:
        req.setNoAttributes()
    shapes, attrs, index = {}, {}, QgsSpatialIndex()
    for count, f in enumerate(rel.getFeatures(req)):
        if not f.hasGeometry():
            continue
        g = QgsGeometry(f.geometry())
        g.transform(tx)
        if areas:                       # un polígono cuenta donde está su centro: no se repite en el vecino que toca
            g = g.pointOnSurface()
        f.setGeometry(g)
        shapes[f.id()] = g
        attrs[f.id()] = [None if _is_null(f[c]) else f[c] for c in want]
        index.addFeature(f)
        if count % 5000 == 0:
            background._notify(1, rel.name())
            _breathe()
    from qgis.core import QgsDistanceArea
    ruler = QgsDistanceArea()
    ruler.setSourceCrs(cov.crs(), QgsProject.instance().transformContext())
    ruler.setEllipsoid("WGS84")
    out = {}
    for done, f in enumerate(pages):
        geom = f.geometry()
        engine = QgsGeometry.createGeometryEngine(geom.constGet())
        engine.prepareGeometry()
        hits = []
        for i in index.intersects(geom.boundingBox()):
            other = shapes[i]
            if engine.intersects(other.constGet()):
                hits.append(i)
        row = {"n": len(hits)}
        if lines:
            sizes = []
            for i in hits:
                piece = shapes[i] if engine.contains(shapes[i].constGet()) else shapes[i].intersection(geom)
                sizes.append((i, ruler.measureLength(piece)))
            total = sum(m for _i, m in sizes)
            row["km"] = round(total / 1000.0, 2)
        if lines and name_field:        # ríos, caminos…: los más largos, sumando los tramos del mismo nombre
            n = want.index(name_field)
            longest = {}
            for i, meters in sizes:
                if attrs[i][n] is not None:
                    longest[str(attrs[i][n])] = longest.get(str(attrs[i][n]), 0.0) + meters / 1000.0
            row["top"] = [[a, round(b, 2)] for a, b in sorted(longest.items(), key=lambda x: -x[1])[:limit]]
        elif value_field:
            j = want.index(value_field)
            vals = [(i, _number(attrs[i][j])) for i in hits]
            vals = [(i, v) for i, v in vals if v is not None]
            row["sum"] = sum(v for _i, v in vals)
            if name_field:
                n = want.index(name_field)
                vals.sort(key=lambda x: -x[1])
                row["top"] = [[str(attrs[i][n] or "—"), v] for i, v in vals[:limit]]
        if category:
            c = want.index(category)
            counts = {}
            for i in hits:
                key = str(attrs[i][c]) if attrs[i][c] is not None else "—"
                counts[key] = counts.get(key, 0) + 1
            row["cat"] = [[a, b] for a, b in sorted(counts.items(), key=lambda x: (-x[1], x[0]))]
        out[str(f.id())] = row
        if done % 10 == 0:
            background._notify(100.0 * done / max(len(pages), 1), rel.name())
            _breathe()
            if background.cancel_requested():
                raise ToolError("Detuve el dashboard antes de terminar.")
    return out


def _breathe():
    from qgis.PyQt.QtCore import QCoreApplication
    if QCoreApplication.instance() is not None:
        QCoreApplication.processEvents()


def category_field(lyr, most=12):
    """Campo de texto con pocos valores distintos (tipo, clase, uso…); None si no hay."""
    best = None
    for name, label, numeric in _field_info(lyr):
        if numeric:
            continue
        found = lyr.uniqueValues(lyr.fields().indexOf(name), most + 2)
        found = [v for v in found if not _is_null(v)]
        if not 2 <= len(found) <= most:
            continue
        n = normalize(name + " " + label)
        rank = next((i for i, w in enumerate(_CATEGORY) if w in n), 50) + (40 if n.startswith(("cve", "clave", "cod")) else 0)
        if best is None or rank < best[0]:
            best = (rank, name)
    return best[1] if best else None


def _pick_related(cov, wanted, qtools):
    """Capas que se cruzan con las páginas: las pedidas o, si no, hasta dos de puntos o líneas a la vista."""
    if wanted:
        out = []
        more = [str(x)[1:] for x in wanted if str(x).startswith("+")]      # «agrega los ríos»: además de las que ya había
        base = [x for x in wanted if not str(x).startswith("+")]
        if more and not base:
            base = [ly.id() for ly in _pick_related(cov, None, qtools)]
        for ref in base[:max(3 - len(more), 0)] + more if more else base:
            ly = qtools.resolve_layer(ref)
            if not isinstance(ly, QgsVectorLayer) or ly.geometryType() not in (
                    QgsWkbTypes.PointGeometry, QgsWkbTypes.LineGeometry, QgsWkbTypes.PolygonGeometry):
                raise ToolError("'%s' no es una capa vectorial con geometría." % ly.name())
            if ly is not cov and ly not in out:
                out.append(ly)
        return out[:3]
    out = []
    area = cov.extent()
    for ly in _visible(None):
        if isinstance(ly, QgsVectorLayer) and ly is not cov and not D._is_basemap(ly) and \
                ly.geometryType() in (QgsWkbTypes.PointGeometry, QgsWkbTypes.LineGeometry) and 0 < ly.featureCount() <= 200000 and \
                S.role_of(ly.name()) != "contour" and _to(ly.extent(), ly.crs(), cov.crs()).intersects(area):
            out.append(ly)
    return out[:2]


# ------------------------------------------------------------------------------------------------- piezas del dashboard
class _Board:
    """Coloca las tarjetas y gráficas de un dashboard con el estilo del mapa."""

    def __init__(self, lay, st, dark, k, lang):
        self.lay, self.st, self.k, self.lang, self.dark = lay, st, k, lang, dark
        self.w = A.words(lang)
        light = st.get("like") != "oscuro" and not dark
        self.card = st["page"] if light else st["land"]
        self.back = (st["map"] if normalize(st["map"]) != normalize(st["page"]) else "#F1F2F6") if light else st["page"]
        family, _all = D._family("sans")
        soft = FX._mix(st["accent"], self.card, 0.62)
        series = list(SERIES_DARK if dark else SERIES_LIGHT)
        if "wada" in st:            # las gráficas con la misma combinación, sin los tonos que se pierden en la tarjeta
            low, high = (50, 88) if dark else (28, 68)
            labs = [wada.hex_to_lab(c) for c in S.palette_categories(st, 6)]
            series = [wada.lab_to_hex((min(max(v[0], low), high), v[1], v[2])) for v in labs]
            series = [c for c in dict.fromkeys(series) if normalize(c) != normalize(st["accent"])]
        self.look = A.Look(st["ink"], st["muted"], FX._mix(st["rule"], self.card, 0.45), st["accent"], self.card,
                           [st["accent"]] + series, family, soft)

    def panel(self, rect, name):
        shape = D._block(self.lay, rect, self.card, name)
        shape.setCornerRadius(QgsLayoutMeasurement(2.0 * self.k, _mm()))
        shape.setSymbol(QgsFillSymbol.createSimple({"color": self.card, "outline_color": self.st["rule"],
                                                    "outline_width": "%g" % (0.12 * self.k)}))
        return shape

    def kpi(self, rect, i, label, value, note):
        x, y, w, h = rect
        k = self.k
        pad = 3.4 * k
        self.panel(rect, "Tarjeta %d" % (i + 1))
        chars = int((w - 2 * pad) / (1.42 * k))
        D._text(self.lay, A.clip(label, chars), (x + pad, y + 2.6 * k, w - 2 * pad, 4.2 * k),
                D.text_format(8.0 * k, self.st["muted"], "Medium"), "Dato %d" % (i + 1))
        size = 19.0 if w > 34 * k else 15.0
        D._text(self.lay, "[%% %s %%]" % value, (x + pad, y + 6.6 * k, w - 2 * pad, 9.0 * k),
                D.text_format(size * k, self.st["ink"], "DemiBold"), "Cifra %d" % (i + 1))
        if note:
            D._text(self.lay, "[%% %s %%]" % note, (x + pad, y + 15.6 * k, w - 2 * pad, 4.0 * k),
                    D.text_format((7.4 if w > 42 * k else 6.4) * k, self.st["muted"]), "Nota %d" % (i + 1))

    def chart(self, rect, i, title, build):
        """`build(ancho, alto)` devuelve la expresión de la imagen."""
        x, y, w, h = rect
        k = self.k
        pad = 3.8 * k
        self.panel(rect, "Panel %d" % (i + 1))
        chars = int((w - 2 * pad) / (1.62 * k))
        D._text(self.lay, A.clip(title, chars), (x + pad, y + 2.8 * k, w - 2 * pad, 5.0 * k),
                D.text_format(9.2 * k, self.st["ink"], "DemiBold"), "Título de gráfica %d" % (i + 1))
        box = (x + pad, y + 9.4 * k, w - 2 * pad, h - 9.4 * k - pad)
        pic = QgsLayoutItemPicture(self.lay)
        pic.setId("Gráfica %d" % (i + 1))
        pic.setPicturePath("", _enum(QgsLayoutItemPicture, "Format", "FormatSVG"))
        pic.setResizeMode(_enum(QgsLayoutItemPicture, "ResizeMode", "Zoom"))
        self.lay.addLayoutItem(pic)
        _place(pic, box)
        _define(pic, "PictureSource", build(box[2], box[3]))
        return pic


def _aggregate(lyr, kind, expression, where=None, order=None):
    out = "aggregate(%s, '%s', %s" % (A.s(lyr.id()), kind, expression)
    if where:
        out += ", filter:=%s" % where
    if order:
        out += ", order_by:=%s" % order
    return out + ")"


def _unit(kind):
    return " %" if kind == "pct" else ""


def _paint(mp, lyr, field, st, k, categories=None, colors=None):
    """Colorea la capa dentro del mapa por el dato principal si aún tiene el color al azar de QGIS. [(color)] o []."""
    from qgis.core import QgsCategorizedSymbolRenderer, QgsGraduatedSymbolRenderer, QgsRendererCategory, QgsRendererRange, QgsSymbol
    from ..core import pastel
    overrides = dict(mp.layerStyleOverrides())
    clone = lyr.clone()
    if overrides.get(lyr.id()):
        QgsMapLayerStyle(overrides[lyr.id()]).writeToLayer(clone)
    legend = []
    if categories:
        base = D._design_symbol(lyr, st, "claro", 0, k)
        cats = []
        for value, color in zip(categories, colors):
            sym = base.clone()
            sym.setColor(QColor(color))
            cats.append(QgsRendererCategory(value, sym, str(value)))
        rest = base.clone()
        rest.setColor(QColor(colors[-1]))
        cats.append(QgsRendererCategory(None, rest, "…"))
        clone.setRenderer(QgsCategorizedSymbolRenderer(field, cats))
    else:
        vals = sorted(v for v in _values(lyr, field).values() if v is not None)
        distinct = sorted(set(vals))
        if len(distinct) < 4:
            return []
        n = 5 if len(distinct) >= 10 else 4 if len(distinct) >= 6 else 3
        cuts = [vals[0]] + [vals[min(int(round(len(vals) * i / float(n))), len(vals) - 1)] for i in range(1, n)] + [vals[-1]]
        cuts = sorted(set(cuts))
        if ("wada" in st or st.get("effect") == "glow") and st.get("ramp"):
            ramp = [st["ramp"][int(round(i * (len(st["ramp"]) - 1) / max(len(cuts) - 2.0, 1)))] for i in range(len(cuts) - 1)]
        elif st.get("recolor"):
            ramp = pastel.ramp("pastel", len(cuts) - 1)
        else:                           # un solo tono, de claro a oscuro, con el color del estilo
            low, steps = FX._mix(st["accent"], st["map"], 0.82), max(len(cuts) - 2, 1)
            ramp = [FX._mix(low, st["accent"], i / float(steps)) for i in range(len(cuts) - 1)]
        ranges = []
        for i in range(len(cuts) - 1):
            sym = QgsSymbol.defaultSymbol(lyr.geometryType())
            sym.setColor(QColor(ramp[i]))
            D._soften(sym, st, max(lyr.featureCount(), 0), k)
            ranges.append(QgsRendererRange(cuts[i], cuts[i + 1], sym, S.range_label(cuts[i], cuts[i + 1], _lang())))
            legend.append(ramp[i])
        clone.setRenderer(QgsGraduatedSymbolRenderer(field, ranges))
        legend = [legend, cuts]
    data = QgsMapLayerStyle()
    data.readFromLayer(clone)
    overrides[lyr.id()] = data.xmlData()
    mp.setLayerStyleOverrides(overrides)
    mp.setKeepLayerStyles(True)
    return legend


def _existing_colors(lyr):
    """(campo, colores, cortes) si la persona ya la pintó por clases: el dashboard respeta esos colores."""
    r = lyr.renderer()
    if r is None or r.type() != "graduatedSymbol":
        return None
    ranges = r.ranges()
    if not ranges:
        return None
    return r.classAttribute(), [x.symbol().color().name() for x in ranges], \
        [ranges[0].lowerValue()] + [x.upperValue() for x in ranges]


# ------------------------------------------------------------------------------------------------- exportar
def _out_folder(folder, name):
    if folder:
        return os.path.expanduser(folder)
    project = QgsProject.instance()
    base = project.readEntry("owen", "output_folder", "")[0] or project.homePath()
    if not base:
        try:
            from ..core import settings
            base = settings.download_dir()
        except Exception:  # noqa: BLE001
            base = ""
    if not base or not os.path.isdir(base):
        base = os.path.join(os.path.expanduser("~"), "Documents")
        if not os.path.isdir(base):
            base = os.path.expanduser("~")
    return os.path.join(base, A.file_name(name))


def export_pages(lay, fmt="pdf", single=True, folder=None, dpi=None):
    """(archivos escritos, carpeta, páginas, ¿se detuvo?). Sin pisar lo que ya había."""
    fmt = {"jpeg": "jpg", "imagen": "png", "imagenes": "png", "foto": "jpg"}.get(normalize(fmt or "pdf").lstrip("."),
                                                                                 normalize(fmt or "pdf").lstrip("."))
    if fmt not in ("pdf", "png", "jpg", "svg"):
        raise ToolError("Formato no soportado: %s" % fmt)
    single = single and fmt == "pdf"
    atlas = lay.atlas()
    total = atlas.updateFeatures()
    if not total:
        raise ToolError("El atlas de '%s' no tiene páginas: revisa su filtro." % lay.name())
    wanted = _out_folder(folder, lay.name())
    path, i = wanted, 2
    if not single:                      # carpeta nueva por exportación: no se mezclan páginas viejas
        while os.path.isdir(path) and os.listdir(path):
            path, i = "%s %d" % (wanted, i), i + 1
    elif not folder:
        path = os.path.dirname(wanted)
    os.makedirs(path, exist_ok=True)
    dpi = float(dpi or (300 if fmt in ("pdf", "svg") else 200))
    ok = _enum(QgsLayoutExporter, "ExportResult", "Success")
    files, used = [], set()
    if single:
        from qgis.core import QgsFeedback
        target, i = os.path.join(path, A.file_name(lay.name()) + ".pdf"), 2
        while os.path.exists(target):
            target, i = os.path.join(path, "%s %d.pdf" % (A.file_name(lay.name()), i)), i + 1
        settings = QgsLayoutExporter.PdfExportSettings()
        settings.dpi = dpi
        feedback = QgsFeedback()

        def tick(pct):
            background._notify(pct, lay.name())
            _breathe()
            if background.cancel_requested():
                feedback.cancel()
        feedback.progressChanged.connect(tick)
        res = QgsLayoutExporter.exportToPdf(atlas, target, settings, feedback)
        res = res[0] if isinstance(res, tuple) else res
        if feedback.isCanceled():
            return ([target] if os.path.exists(target) else []), path, total, True
        if res != ok:
            raise ToolError("La exportación del atlas falló (código %s)." % res)
        return [target], path, total, False
    width = len(str(total))
    stopped = False
    atlas.beginRender()
    try:
        for n in range(total):
            if background.cancel_requested():
                stopped = True
                break
            if not atlas.seekTo(n):
                continue
            page = A.file_name(lay.reportContext().feature().isValid() and atlas.nameForPage(n) or str(n + 1))
            target = os.path.join(path, A.file_name("%s %s" % (str(n + 1).zfill(width), page), used) + "." + fmt)
            exporter = QgsLayoutExporter(lay)
            if fmt == "pdf":
                settings = QgsLayoutExporter.PdfExportSettings()
                settings.dpi = dpi
                res = exporter.exportToPdf(target, settings)
            elif fmt == "svg":
                res = exporter.exportToSvg(target, QgsLayoutExporter.SvgExportSettings())
            else:
                settings = QgsLayoutExporter.ImageExportSettings()
                settings.dpi = dpi
                res = exporter.exportToImage(target, settings)
            if res != ok:
                raise ToolError("La página %d de %d no se pudo guardar (código %s) en %s." % (n + 1, total, res, path))
            files.append(target)
            background._notify(100.0 * (n + 1) / total, "%d / %d" % (n + 1, total))
            _breathe()
    finally:
        atlas.endRender()
        atlas.first()
    return files, path, total, stopped


def _export_message(files, path, total, stopped):
    if stopped:
        return "Detuve la exportación: quedaron %d de %d páginas en %s." % (len(files), total, path)
    if len(files) == 1 and total > 1:
        return "Exporté un PDF con %d páginas: %s." % (total, files[0])
    return "Exporté %d archivos a %s." % (len(files), path)


_STYLE_DOC = "claro | oscuro | atlas | pastel | brillo | recorte | suizo | academico"


def _style_of(o):
    """(estilo, sus colores, ¿es oscuro?, texto de la combinación de Wada o "")."""
    key, drawn = S.flat_style(o["style"] or "claro")
    st, extra = S.STYLES[key], " " + tr(S.FLAT_NOTE) if drawn else ""
    note = ""
    if normalize(str(o["palette"] or "")) in ("no", "ninguna", "ninguno"):
        o["palette"] = None
    if o["palette"]:
        try:
            st, text = S.with_palette(key, o["palette"])
        except ValueError as exc:
            raise ToolError(str(exc))
        note = " Colores de Sanzo Wada, combinación %s." % text
    return key, st, st.get("like", key) == "oscuro", note + extra


def _shared_params():
    return [Param("names", "array", "sólo estas entidades, por nombre", required=False),
            Param("top", "integer", "sólo las N con el valor más alto de `by`", required=False),
            Param("by", "string", "campo para ordenar o elegir las primeras (-campo = de menor a mayor)", required=False),
            Param("filter", "string", "expresión para limitar las páginas", required=False),
            Param("style", "string", _STYLE_DOC, required=False),
            Param("palette", "string", "colores de Sanzo Wada: número (1 a 348) o cómo son («azules suaves»)", required=False),
            Param("size", "string", "hoja, presentacion, cuadrado o historia", required=False),
            Param("orientation", "string", "vertical | horizontal", required=False)]


def _export_params():
    return [Param("export", "boolean", "exportar todas las páginas", required=False, default=False),
            Param("format", "string", "pdf | png | jpg | svg", required=False),
            Param("single_pdf", "boolean", "un solo PDF con todas las páginas", required=False, default=False),
            Param("folder", "string", "carpeta de salida", required=False)]


_ALIASES = {"coverage": "layer", "cobertura": "layer", "campo": "field", "name": "field", "exportar": "export",
            "carpeta": "folder", "path": "folder", "expression": "filter", "titulo": "title", "subtitulo": "subtitle",
            "estilo": "style", "paleta": "palette", "combinacion": "palette", "tamano": "size", "formato": "format", "nombres": "names", "pages": "names",
            "ordenar": "by", "order_by": "by", "escala": "scale", "hojas": "grid", "campos": "fields",
            "variables": "fields", "graficas": "charts", "chart": "charts", "capas": "related"}


def register(qtools):
    reg = qtools.registry

    def _done(lay, name, message, export, format, single_pdf, folder, count, extra=None):
        out = {"layout": name, "pages": count}
        if export:
            files, path, total, stopped = export_pages(lay, format or "pdf", bool(single_pdf), folder)
            message += " " + _export_message(files, path, total, stopped)
            out.update(path=files[0] if len(files) == 1 else path, files=len(files))
        elif count > 1:
            message += " Cambia de página con las flechas del menú Atlas; para sacarlos todos dime «exporta el atlas en PDF»."
        _preview(qtools, lay)
        out.update(extra or {}, message=message)
        return out

    @reg.tool("create_atlas",
              "Mapas en serie (atlas): un mapa por cada entidad de una capa (cada municipio, cuenca, ruta o escuela) con su "
              "nombre de título, la entidad resaltada, escala propia, simbología y ubicación. names, top+by o filter eligen "
              "páginas; grid divide una zona en N hojas (o a la escala dada). export=true las guarda todas.",
              [Param("layer", "string", "capa de cobertura (una página por entidad)", required=False),
               Param("field", "string", "campo con el nombre de cada página", required=False),
               Param("title", "string", "título; acepta {campo}, p. ej. Municipio de {NOMGEO}", required=False),
               Param("subtitle", "string", "subtítulo; acepta {campo}", required=False)] + _shared_params() + [
               Param("scale", "number", "la misma escala en todas, p. ej. 50000", required=False),
               Param("same_scale", "boolean", "una sola escala en la que quepan todas", required=False),
               Param("highlight", "boolean", "resaltar la entidad de cada página", required=False, default=True),
               Param("only_feature", "boolean", "ocultar lo que queda fuera de la entidad", required=False, default=False),
               Param("grid", "integer", "dividir la capa en estas hojas (0 = las que pida la escala)", required=False),
               Param("layers", "array", "capas del mapa (si no, las visibles)", required=False),
               Param("author", "string", "quién lo elaboró", required=False),
               Param("source", "string", "fuente de los datos", required=False),
               Param("layout", "string", "layout existente que se vuelve atlas", required=False)] + _export_params(),
              risk=RISK_EDIT, aliases=dict(_ALIASES))
    def create_atlas(layer=None, field=None, title=None, subtitle=None, names=None, top=None, by=None, filter=None, style=None,
                     palette=None, size=None, orientation=None, scale=None, same_scale=None, highlight=True, only_feature=False, grid=None,
                     layers=None, author=None, source=None, layout=None, export=False, format=None, single_pdf=False,
                     folder=None):
        options = dict(layer=layer, field=field, title=title, subtitle=subtitle, names=names, top=top, by=by, filter=filter,
                       style=style, palette=palette, size=size, orientation=orientation, scale=scale, same_scale=same_scale,
                       highlight=None if highlight else False, only_feature=only_feature or None, grid=grid, layers=layers,
                       author=author, source=source)
        old = resolve_layout(layout) if layout else None
        tool, before = stored(old) if old is not None else (None, {})
        if tool == "create_atlas":      # rehacer uno de Owen con algún cambio
            merged = dict(before, **{k: v for k, v in options.items() if v is not None})
            return _series(merged, old, export, format, single_pdf, folder)
        if old is not None:
            return _convert(old, options, export, format, single_pdf, folder)
        return _series(options, None, export, format, single_pdf, folder)

    def _coverage(ref, polygon=False):
        if not ref:
            raise ToolError("¿Qué capa recorre el atlas (una página por entidad)?")
        cov = qtools.resolve_layer(ref)
        if not isinstance(cov, QgsVectorLayer) or cov.geometryType() not in (
                QgsWkbTypes.PointGeometry, QgsWkbTypes.LineGeometry, QgsWkbTypes.PolygonGeometry):
            raise ToolError("'%s' no es una capa vectorial con geometría." % cov.name())
        return cov

    def _titles(cov, name_field, pages, title, subtitle):
        """(plantilla del título, título más largo, plantilla del subtítulo, subtítulo más largo)."""
        names = [f.name() for f in cov.fields()]
        title = (title or "").strip() or ("{%s}" % name_field if name_field else cov.name() + " {pagina}")
        subtitle = (subtitle or "").strip()
        rows = [{n: f[n] for n in names} for f in pages]

        def longest(text):
            return max((A.fill(text, names, r, name_field) for r in rows), key=len) if text else ""

        numbers = {}
        for n, _label, numeric in _field_info(cov):
            if numeric and "{" in title + subtitle and normalize(n) in normalize(title + subtitle):
                numbers[n] = A.decimals_for(_values(cov, n).values(), A.value_kind(n, label_of(cov, n)))

        def expression(text):
            out = A.template(text, names, name_field, numbers, _lang())
            return out if name_field else out.replace("{pagina}", "[% @atlas_featurenumber %]")
        return expression(title), longest(title), expression(subtitle), longest(subtitle)

    def _convert(lay, o, export, format, single_pdf, folder):
        """Un layout de la persona se vuelve atlas sin cambiarle el diseño."""
        cov = _coverage(o["layer"])
        maps = [i for i in lay.items() if isinstance(i, QgsLayoutItemMap)]
        if not maps:
            raise ToolError("El layout '%s' no tiene mapa." % lay.name())
        name_field = _find_field(cov, o["field"]) if o["field"] else _name_field(cov)
        expression, order = page_filter(cov, name_field, o["names"], o["top"], o["by"], o["filter"])
        pages = _pages(cov, expression)
        if not pages:
            raise ToolError("Ninguna entidad de '%s' cumple esa condición: no habría páginas." % cov.name())
        previous = D._keep_layout(lay)
        name = lay.name()

        def undo():
            now = _manager().layoutByName(name)
            if now is not None:
                _manager().removeLayout(now)
            previous()
        mp = max(maps, key=lambda i: i.sizeWithUnits().width() * i.sizeWithUnits().height())
        _setup_atlas(lay, cov, name_field, expression, order)
        _drive_map(mp, cov, pages, o["scale"], o["same_scale"])
        text = _titles(cov, name_field, pages, o["title"], None)[0]
        for it in _items(lay):
            if isinstance(it, QgsLayoutItemLabel) and "[%" not in it.text() and (
                    R.is_placeholder(it.text()) or not it.text().strip() or normalize(it.id()) in ("titulo", "title")):
                it.setText(text)
                break
        for bar in _items(lay):
            if isinstance(bar, QgsLayoutItemScaleBar) and not o["scale"] and not o["same_scale"]:
                _fit_scalebar(lay, bar.sizeWithUnits().width())
                break
        qtools._push_undo("atlas en '%s'" % name, undo)
        _LAST_CREATED[0] = name
        return _done(lay, name, "El layout '%s' ahora es un atlas: %d páginas, una por cada entidad de '%s'." % (
            name, len(pages), cov.name()), export, format, single_pdf, folder, len(pages))

    def _series(o, old, export, format, single_pdf, folder):
        o = dict({k: None for k in ("layer", "field", "title", "subtitle", "names", "top", "by", "filter", "style", "palette", "size",
                                    "orientation", "scale", "same_scale", "highlight", "only_feature", "grid", "layers",
                                    "author", "source")}, **o)
        project = QgsProject.instance()
        lang = _lang()
        sheets = o["grid"] is not None
        target = qtools.resolve_layer(o["layer"]) if o["layer"] else None
        if sheets and target is None:
            raise ToolError("¿Qué capa o zona divido en hojas?")
        cov = None if sheets else _coverage(o["layer"])
        key, st, dark, wada_note = _style_of(o)
        name_field, pages, order, expression = None, [], None, ""
        if cov is not None:
            name_field = _find_field(cov, o["field"]) if o["field"] else _name_field(cov)
            expression, order = page_filter(cov, name_field, o["names"], o["top"], o["by"], o["filter"])
            pages = _pages(cov, expression)
            if not pages:
                raise ToolError("Ninguna entidad de '%s' cumple esa condición: no habría páginas." % cov.name())
            t_expr, t_long, s_expr, s_long = _titles(cov, name_field, pages, o["title"], o["subtitle"] or (
                cov.name() if not R.looks_like_field(cov.name()) else R.pretty_name(cov.name())))
        else:
            clean = R.pretty_name(target.name()) if R.looks_like_field(target.name()) else target.name()
            t_expr = t_long = o["title"] or clean
            s_expr, s_long = {"en": "Sheet %s", "pt": "Folha %s", "fr": "Feuille %s"}.get(lang, "Hoja %s") % '[% "hoja" %]', "Hoja A1"
        use = [qtools.resolve_layer(x) for x in o["layers"]] if o["layers"] else _visible(cov or target)
        if cov is not None and cov not in use:
            use.append(cov)
        orient = o["orientation"]
        if not orient and not S.parse_screen(o["size"] or ""):          # la hoja según la forma típica de las páginas
            if pages and cov.geometryType() != QgsWkbTypes.PointGeometry:
                tall = sum(1 for f in pages if f.geometry().boundingBox().height() > f.geometry().boundingBox().width() * 1.05)
                orient = "vertical" if tall > len(pages) * 0.6 else "horizontal"
            else:
                orient = "horizontal"
        lay, undo = _base(qtools, dict(
            title=t_long or " ", subtitle=s_long, layer=(cov or target).id(), layers=[ly.id() for ly in use], style=key, palette=o["palette"],
            size=o["size"] or "carta", orientation=orient, author=o["author"], source=o["source"], ranking=False,
            labels=not o["only_feature"]))
        private = []
        try:
            mp = _item(lay, "Mapa")
            k = _unit_of(lay)
            if sheets:
                cov, sheet_scale = _grid_layer(qtools, target, mp, o["grid"] or None, o["scale"] if not o["grid"] else None)
                private.append(cov)         # sale con «deshacer»
                name_field = "hoja"
                pages = _pages(cov, "")
            elif len(use) > 1 and cov.geometryType() == QgsWkbTypes.PolygonGeometry and D._is_default(cov) and \
                    any(ly.type() != cov.type() or ly.geometryType() == QgsWkbTypes.PolygonGeometry
                        for ly in use[use.index(cov) + 1:]):
                _outline_override(mp, cov, st, k)
            count = _setup_atlas(lay, cov, name_field, expression, order)
            if sheets:
                lay.atlas().setSortExpression('"fila" * 1000 + "columna"')
                lay.atlas().updateFeatures()
                mp.setAtlasDriven(True)
                mp.setAtlasScalingMode(_enum(QgsLayoutItemMap, "AtlasScalingMode", "Auto"))
                mp.setAtlasMargin(0.0)
                _define(mp, "MapScale", repr(float(sheet_scale)))
            else:
                _drive_map(mp, cov, pages, o["scale"], o["same_scale"], wide=not mp.crs().authid() or _wide(cov))
            stack = list(mp.layers())
            if o["highlight"] is not False and not sheets:
                veil = highlight_layers(cov, st, k, dark, bool(o["only_feature"]))
                for ly in veil:
                    project.addMapLayer(ly, False)
                    private.append(ly)
                stack = veil + stack
            mp.setLayers(stack)
            _item(lay, "Título").setText(t_expr)
            if _item(lay, "Subtítulo") is not None:
                _item(lay, "Subtítulo").setText(s_expr)
            _page_label(lay, st, k, lang)
            box = _item(lay, "Escala numérica").sizeWithUnits()
            _fit_scalebar(lay, box.width())
            inset = _item(lay, "Localización")
            if inset is not None:
                where = _locator_layer(cov, st, k)
                project.addMapLayer(where, False)
                private.append(where)
                inset.overviews().clear() if hasattr(inset.overviews(), "clear") else inset.overview().setLinkedMap(None)
                inset.setLayers([where] + [ly for ly in inset.layers() if "países" in ly.name()])
                near = A.main_extent([_parts(f.geometry()) for f in cov.getFeatures()]) if \
                    cov.geometryType() == QgsWkbTypes.PolygonGeometry and cov.featureCount() <= 3000 else None
                ext = _to(QgsRectangle(*near) if near else cov.extent(), cov.crs(), inset.crs())
                ext.scale(1.12)
                inset.zoomToExtent(ext)
        except Exception:
            undo()
            for ly in private:
                if project.mapLayer(ly.id()) is not None:
                    project.removeMapLayer(ly.id())
            raise
        title = o["title"] if o["title"] and "{" not in o["title"] else None
        name = _finish(qtools, lay, title or "Atlas %s" % (target.name() if sheets else cov.name()), undo, private, o,
                       "create_atlas", old)
        if sheets:
            message = "Dividí '%s' en %d hojas a escala 1:%s en el layout '%s'; la capa '%s' muestra cuál es cada una." % (
                target.name(), count, norma.group_thousands(sheet_scale, lang), name, cov.name())
        elif count == 1:
            message = "Hice el atlas '%s' con una sola página, con estilo %s." % (name, key)
        else:
            message = "Hice el atlas '%s': %d mapas, uno por cada entidad de '%s', con estilo %s." % (name, count, cov.name(), key)
        message += wada_note
        return _done(lay, name, message, export, format, single_pdf, folder, count)

    def _unit_of(lay):
        s = lay.pageCollection().pages()[0].pageSize()
        o = [round(x, 1) for x in sorted((s.width(), s.height()))]
        screen = any(sorted(round(v, 1) for v in dims) == o for dims in S.SCREENS.values())
        return S.unit(s.width(), s.height(), screen)

    def _page_label(lay, st, k, lang, rect=None):
        w = lay.pageCollection().pages()[0].pageSize().width()
        rect = rect or (w - 12.0 * k - 40.0 * k, 8.6 * k, 40.0 * k, 4.4 * k)
        D._text(lay, "[%% @atlas_featurenumber || ' %s ' || @atlas_totalfeatures %%]" % A.words(lang)["of"], rect,
                D.text_format(8.0 * k, st["muted"], "Medium"), "Página", right=True)

    # ------------------------------------------------------------------------------------------- exportar un atlas
    @reg.tool("export_atlas",
              "Exporta todas las páginas de un atlas o dashboard que ya existe: un PDF con todas (single_pdf=true) o un archivo "
              "por página en pdf, png, jpg o svg con el nombre de cada entidad.",
              [Param("layout", "string", "layout con atlas (si no, el último)", required=False),
               Param("format", "string", "pdf | png | jpg | svg", required=False, default="pdf"),
               Param("single_pdf", "boolean", "un solo PDF con todas las páginas", required=False, default=True),
               Param("folder", "string", "carpeta de salida", required=False),
               Param("dpi", "integer", "resolución", required=False)],
              risk=RISK_EDIT, aliases={"formato": "format", "carpeta": "folder", "path": "folder", "resolucion": "dpi"})
    def export_atlas(layout=None, format="pdf", single_pdf=True, folder=None, dpi=None):
        have = [l for l in _manager().printLayouts() if l.atlas().enabled()]
        if not have:
            raise ToolError("No hay ningún atlas en el proyecto. Pídeme por ejemplo «un mapa por cada municipio».")
        if layout:
            lay = resolve_layout(layout)
            if not lay.atlas().enabled():
                raise ToolError("El layout '%s' no es un atlas (tiene una sola página). Atlas: %s." % (
                    lay.name(), ", ".join(l.name() for l in have)))
        else:
            lay = next((l for l in have if l.name() == _LAST_CREATED[0]), have[-1])
        files, path, total, stopped = export_pages(lay, format, bool(single_pdf), folder, dpi)
        return {"message": _export_message(files, path, total, stopped), "layout": lay.name(), "pages": total,
                "path": files[0] if len(files) == 1 else path, "files": len(files)}

    # ------------------------------------------------------------------------------------------- dashboard
    @reg.tool("create_dashboard",
              "Dashboard (tablero) en un layout: tarjetas con cifras, mapa, gráficas y tablas de cualquier capa. Con polígonos "
              "hace una página por entidad con el atlas y todo cambia en cada una (lugar que ocupa, evolución, lo que hay "
              "dentro de otras capas); summary=true o una capa de puntos o líneas da una sola hoja con el resumen.",
              [Param("layer", "string", "capa del dashboard", required=False),
               Param("fields", "array", "campos para las cifras (si no, los más importantes)", required=False),
               Param("charts", "array", "linea | barras | dona | ranking | categorias | tabla (si no, según los datos); +dona la suma a las que hay",
                     required=False),
               Param("related", "array", "capas que se cuentan dentro de cada entidad, p. ej. escuelas; +ríos la suma", required=False),
               Param("category", "string", "campo de categorías", required=False),
               Param("title", "string", "título; acepta {campo}", required=False),
               Param("subtitle", "string", "subtítulo", required=False),
               Param("field", "string", "campo con el nombre de cada entidad", required=False),
               Param("summary", "boolean", "una sola hoja con el total de la capa", required=False)] + _shared_params() + [
               Param("author", "string", "quién lo elaboró", required=False),
               Param("source", "string", "fuente de los datos", required=False),
               Param("layout", "string", "dashboard existente que se rehace con los cambios", required=False)] + _export_params(),
              risk=RISK_EDIT, aliases=dict(_ALIASES))
    def create_dashboard(layer=None, fields=None, charts=None, related=None, category=None, title=None, subtitle=None,
                         field=None, summary=None, names=None, top=None, by=None, filter=None, style=None, palette=None,
                         size=None, orientation=None, author=None, source=None, layout=None, export=False, format=None,
                         single_pdf=False, folder=None):
        o = dict(layer=layer, fields=fields, charts=charts, related=related, category=category, title=title,
                 subtitle=subtitle, field=field, summary=summary, names=names, top=top, by=by, filter=filter, style=style,
                 palette=palette, size=size, orientation=orientation, author=author, source=source)
        old = None
        if layout:
            old = resolve_layout(layout)
            tool, before = stored(old)
            if tool != "create_dashboard":
                raise ToolError("'%s' no es un dashboard de Owen: dime de qué capa hago uno nuevo." % old.name())
            for k in ("charts", "related"):
                if before.get(k) and any(str(x).startswith("+") for x in o[k] or []):
                    o[k] = list(before[k]) + [x for x in o[k] if x not in before[k]]
            o = dict(before, **{k: v for k, v in o.items() if v is not None})
            o = dict({k: None for k in ("layer", "fields", "charts", "related", "category", "title", "subtitle", "field",
                                        "summary", "names", "top", "by", "filter", "style", "palette", "size", "orientation",
                                        "author", "source")}, **o)
        lyr = _coverage(o["layer"])
        lang = _lang()
        w = A.words(lang)
        polygons = lyr.geometryType() == QgsWkbTypes.PolygonGeometry
        paged = polygons and not o["summary"] and lyr.featureCount() > 1
        name_field = _find_field(lyr, o["field"]) if o["field"] else _name_field(lyr)
        expression, order = page_filter(lyr, name_field, o["names"], o["top"], o["by"], o["filter"])
        pages = _pages(lyr, expression)
        if not pages:
            raise ToolError("Ninguna entidad de '%s' cumple esa condición: no habría páginas." % lyr.name())
        info = _field_info(lyr)
        chosen = [_find_field(lyr, f) for f in o["fields"] or []]
        numeric = {n for n, _l, num in info if num}
        words_only = [f for f in chosen if f not in numeric]
        chosen = [f for f in dict.fromkeys(chosen) if f in numeric]
        years = A.year_series([(n, label_of(lyr, n), num) for n, _l, num in info])
        past = {f for _b, items in A.year_series([(n, label_of(lyr, n), num) for n, _l, num in info], 2) for _y, f in items[:-1]}
        past |= {items[-1][1] for _b, items in years[1:]}
        auto = [f for f in A.numeric_fields(info) if f not in past]      # de cada tema, sólo el año más reciente
        fields = chosen or auto[:4]
        main = fields[0] if fields else None
        category = _find_field(lyr, o["category"]) if o["category"] else words_only[0] if words_only else \
            category_field(lyr) if not paged else None
        kinds = [k2 for k2 in (_chart_kind(c) for c in o["charts"] or []) if k2]
        if any(str(c).startswith("+") for c in o["charts"] or []):
            kinds.append("mas")                 # «agrega una dona»: ella primero y luego las que ya salían solas
        values = {f: _values(lyr, f) for f in fields}
        kind_of = {f: A.value_kind(f, label_of(lyr, f)) for f in fields}
        dec = {f: A.decimals_for(values[f].values(), kind_of[f]) for f in fields}
        links = _pick_related(lyr, o["related"], qtools) if paged else []
        # ---- lo que se cuenta una sola vez
        data, fixed, total_km = {}, {}, 0.0
        crossed = []
        for i, rel in enumerate(links):
            rel_info = _field_info(rel)
            rel_name = _name_field(rel) if D._name_field(rel) else None
            rel_value = next(iter(A.numeric_fields(rel_info)), None)
            if rel_value and A.value_kind(rel_value, label_of(rel, rel_value)) != "total" and not rel_name:
                rel_value = None
            rel_cat = category_field(rel)
            data["owen_cruce_%d" % (i + 1)] = cross(pages, lyr, rel, rel_cat, rel_name, rel_value)
            crossed.append((rel, rel_cat, rel_name, rel_value, "owen_cruce_%d" % (i + 1)))
        if paged:
            from qgis.core import QgsDistanceArea
            ruler = QgsDistanceArea()
            ruler.setSourceCrs(lyr.crs(), QgsProject.instance().transformContext())
            ruler.setEllipsoid("WGS84")
            data["owen_area"] = {str(f.id()): round(ruler.measureArea(f.geometry()) / 1e6, 3) for f in pages}

            if name_field and len(pages) > 2:
                tags = {f.id(): "—" if _is_null(f[name_field]) else str(f[name_field]) for f in pages}
                size_order = sorted(tags, key=lambda i: -data["owen_area"][str(i)])
                fixed["area"] = (w["area"] + " (km²)", [tags[i] for i in size_order], [data["owen_area"][str(i)] for i in size_order],
                                 size_order)
        elif lyr.geometryType() == QgsWkbTypes.LineGeometry:
            from qgis.core import QgsDistanceArea
            ruler = QgsDistanceArea()
            ruler.setSourceCrs(lyr.crs(), QgsProject.instance().transformContext())
            ruler.setEllipsoid("WGS84")
            by_name = {}
            for f in pages:
                km = ruler.measureLength(f.geometry()) / 1000.0
                total_km += km
                if name_field and not _is_null(f[name_field]):
                    by_name[str(f[name_field])] = by_name.get(str(f[name_field]), 0.0) + km
            longest = sorted(by_name.items(), key=lambda x: -x[1])[:A.MAX_ROWS]
            if len(longest) > 1:
                fixed["length"] = (w["km"], [a for a, _b in longest], [round(b, 2) for _a, b in longest], None)

        def here(var, item=None):
            out = "map_get(from_json(@%s), to_string(@atlas_featureid))" % var
            return "map_get(%s, '%s')" % (out, item) if item else out
        where = "(%s)" % expression if expression and not paged else None
        lid = lyr
        # ---- cifras
        kpis = []
        for f in fields:
            label, kind, unit = label_of(lyr, f), kind_of[f], _unit(kind_of[f])
            clean = label.lstrip("% ") if kind == "pct" else label
            known = [v for v in values[f].values() if v is not None]
            if not known:
                continue
            if paged:
                ahead = _aggregate(lid, "count", "$id", "%s > attribute(@parent, %s)" % (A.q(f), A.s(f)))
                note = "if(%s is null, '', %s || (1 + %s) || %s)" % (A.q(f), A.s(w["rank"] + " "), ahead,
                                                                     A.s(" %s %d" % (w["of"], len(known))))
                whole = sum(known)
                if kind == "total" and whole > 0 and min(known) >= 0:
                    note = "%s || if(%s is null, '', ' · ' || %s || %s)" % (
                        note, A.q(f), A.number_expression("%s / %s * 100" % (A.q(f), _aggregate(lid, "sum", A.q(f))), 1, lang, " %"),
                        A.s(" " + w["total"]))
                elif kind != "total":
                    note = "%s || ' · %s ' || %s" % (note, w["avg"], A.number_expression(_aggregate(lid, "mean", A.q(f)),
                                                                                             dec[f], lang, unit))
                kpis.append((clean, A.number_expression(A.q(f), dec[f], lang, unit), note))
            else:
                total = kind == "total"
                value = A.number_expression(_aggregate(lid, "sum" if total else "mean", A.q(f), where), dec[f], lang, unit)
                low, high = (A.number_expression(_aggregate(lid, x, A.q(f), where), dec[f], lang, unit) for x in ("min", "max"))
                note = "%s || %s || %s || %s" % (A.s(w["range"].split("%s")[0]), low, A.s(w["range"].split("%s")[1]), high)
                kpis.append((clean if total else "%s (%s)" % (clean, w["avg"]), value, note))
        for rel, _c, _n, _v, var in crossed:
            clean = R.pretty_name(rel.name()) if R.looks_like_field(rel.name()) else rel.name()
            if rel.geometryType() == QgsWkbTypes.LineGeometry:
                whole = sum(x.get("km", 0) for x in data[var].values())
                km = "coalesce(%s, 0)" % here(var, "km")
                kpis.append((w["length"] % clean, A.number_expression(km, 1, lang, " km"), _share(km, whole, lang, w)))
            else:
                whole = sum(x["n"] for x in data[var].values())
                n = "coalesce(%s, 0)" % here(var, "n")
                kpis.append((clean, A.number_expression(n, 0, lang), _share(n, whole, lang, w)))
        has_area = any(A._AREA.match(normalize(f)) for f in fields)
        if paged and len(kpis) < 4 and not has_area:
            whole = sum(data["owen_area"].values())
            kpis.append((w["area"], A.number_expression(here("owen_area"), 1 if whole < 20000 else 0, lang, " km²"),
                         _share(here("owen_area"), whole, lang, w)))
        if not paged:
            kpis.insert(0, (w["count"], A.number_expression(_aggregate(lid, "count", "$id", where), 0, lang), ""))
            if total_km:
                kpis.insert(1, (w["km"], A.number_expression(repr(total_km), 0 if total_km >= 100 else 1, lang, " km"), ""))
        kpis = kpis[:5 if chosen else 4]
        # ---- gráficas que pide la persona o que dan los datos
        panels = _panels(lyr, paged, pages, name_field, fields, chosen, kinds, years, info, kind_of, dec, category, crossed,
                         data, here, where, lang, w, fixed)
        if not kpis and not panels:
            raise ToolError("'%s' no tiene datos que resumir: ni números, ni categorías, ni capas encima." % lyr.name())
        # ---- layout: el mapa sale de design_map y lo demás se acomoda alrededor
        key, st, dark, wada_note = _style_of(o)
        if paged:
            t_expr, t_long, s_expr, _s = _titles(lyr, name_field, pages, o["title"], o["subtitle"] or (
                R.pretty_name(lyr.name()) if R.looks_like_field(lyr.name()) else lyr.name()))
        else:
            t_expr = t_long = o["title"] or (R.pretty_name(lyr.name()) if R.looks_like_field(lyr.name()) else lyr.name())
            s_expr = o["subtitle"] or w["main"]
        use = _visible(lyr, tuple(r[0] for r in crossed))
        size = o["size"] or "presentacion"
        lay, undo = _base(qtools, dict(title=t_long or " ", layer=lyr.id(), layers=[ly.id() for ly in use], style=key,
                                       palette=o["palette"], size=size,
                                       orientation=o["orientation"] or "horizontal", author=o["author"], source=o["source"],
                                       inset=False, ranking=False, labels=True))
        private = []
        project = QgsProject.instance()
        try:
            page = lay.pageCollection().pages()[0].pageSize()
            pw, ph = page.width(), page.height()
            k0 = _unit_of(lay)
            k = k0 * 0.86
            texts = {}
            for it in _items(lay):
                if isinstance(it, QgsLayoutItemLabel):
                    texts[it.id()] = it.text()
                if it.id() not in ("Mapa", "Escala gráfica", "Norte"):
                    lay.removeLayoutItem(it)
            board = _Board(lay, st, dark, k, lang)
            lay.pageCollection().setPageStyleSymbol(QgsFillSymbol.createSimple({"color": board.back, "outline_style": "no"}))
            b = A.dashboard_frames(pw, ph, k, len(kpis), len(panels))
            size_pt = next((p for p in (20, 18, 16, 14, 12, 10) if _width(t_long, p * k, st) <= b["title"][2]), 9)
            tx, ty, tw, th = b["title"]
            if st["title"] == "serif":      # la letra con serifa trae más aire arriba
                ty, th = ty - 2.2 * k, th + 2.2 * k
            D._text(lay, t_expr, (tx, ty, tw, th), D.text_format(size_pt * k, st["ink"], "Bold" if st["title"] == "sans" else "DemiBold",
                                                          st["title"]), "Título")
            D._text(lay, s_expr, b["subtitle"], D.text_format(9.5 * k, st["muted"]), "Subtítulo")
            foot = D.text_format(6.8 * k, st["muted"])
            D._text(lay, texts.get("Fuente", ""), b["source"], foot, "Fuente")
            D._text(lay, texts.get("Créditos", ""), b["made"], foot, "Créditos", right=True)
            for i, (rect, spec) in enumerate(zip(b["kpi"], kpis)):
                board.kpi(rect, i, *spec)
            for i, (rect, spec) in enumerate(zip(b["panel"], panels)):
                board.chart(rect, i, spec[0], lambda cw, ch, make=spec[1]: make(cw, ch, k, board.look))
            # ---- mapa
            mp = _item(lay, "Mapa")
            x, y, mw, mh = b["map"]
            card = board.panel(b["map"], "Marco del mapa")
            lay.moveItemToBottom(card)
            colors = _existing_colors(lyr)
            painted = None
            if colors and paged and main and str(lyr.customProperty("owen_auto_field") or "") == colors[0].strip('"'):
                # los colores los puso Owen al bajar el Censo, no la persona: el mapa va con el tema del dashboard
                theme = "DENS" if main == "POBTOT" and lyr.fields().indexOf("DENS") >= 0 else main
                legend = _paint(mp, lyr, theme, st, k)
                if legend:
                    painted, colors = (label_of(lyr, theme), legend[0], legend[1]), None
            if painted:
                pass
            elif colors:
                painted = (label_of(lyr, colors[0]) if lyr.fields().indexOf(colors[0]) >= 0 else "", colors[1], colors[2])
            elif D._is_default(lyr) and paged and main and len(values[main]) >= 4:
                legend = _paint(mp, lyr, main, st, k)
                painted = (label_of(lyr, main), legend[0], legend[1]) if legend else None
            elif D._is_default(lyr) and not paged and category:
                top_values = [c for c, _n in _count(lyr, category, pages)][:5]
                _paint(mp, lyr, category, st, k, top_values, board.look.series)
            strip = 9.0 * k
            _place(mp, (x + 1.2 * k, y + 1.2 * k, mw - 2.4 * k, mh - 2.4 * k - strip))
            mp.setFrameEnabled(False)
            if paged:
                _setup_atlas(lay, lyr, name_field, expression, order)
                _drive_map(mp, lyr, pages, wide=not mp.crs().authid() or _wide(lyr))
                veil = highlight_layers(lyr, dict(st, page=board.card), k, dark)
                for ly in veil:
                    project.addMapLayer(ly, False)
                    private.append(ly)
                mp.setLayers(veil + list(mp.layers()))
                _page_label(lay, st, k, lang, b["page"])
            else:
                box = _to(lyr.extent(), lyr.crs(), mp.crs())
                box.scale(1.08)
                mp.zoomToExtent(box)
            north = _item(lay, "Norte")
            if north is not None:
                _place(north, (x + mw - 9.5 * k, y + 3.0 * k, 6.5 * k, 9.0 * k))
            bar = _item(lay, "Escala gráfica")
            bw = min(34.0 * k, mw * 0.3)
            if bar is not None:
                bar.setTextFormat(D.text_format(6.6 * k, st["ink"]))
                _fit_scalebar(lay, bw)
                from qgis.core import QgsLayoutPoint
                bar.attemptMove(QgsLayoutPoint(x + mw - bw - 3.0 * k, y + mh - strip + 0.4 * k, _mm()))
            if painted:
                _strip(lay, painted, (x + 3.8 * k, y + mh - strip, mw - bw - 10.0 * k, strip), st, k, lang)
            for var, content in data.items():
                QgsExpressionContextUtils.setLayoutVariable(lay, var, json.dumps(content, ensure_ascii=False,
                                                                                separators=(",", ":")))
        except Exception:
            undo()
            for ly in private:
                if project.mapLayer(ly.id()) is not None:
                    project.removeMapLayer(ly.id())
            raise
        title = o["title"] if o["title"] and "{" not in o["title"] else None
        name = _finish(qtools, lay, title or "Dashboard %s" % lyr.name(), undo, private, o, "create_dashboard", old)
        shown = ", ".join([x[0] for x in kpis] + [p[0] for p in panels])
        if paged and len(pages) == 1:
            message = "Hice el dashboard '%s' con una sola página. Tiene: %s." % (name, shown)
        elif paged:
            message = "Hice el dashboard '%s': %d páginas, una por cada entidad de '%s', y todo cambia con cada una. Tiene: %s." % (
                name, len(pages), lyr.name(), shown)
        else:
            message = "Hice el dashboard '%s' con el resumen de '%s'. Tiene: %s." % (name, lyr.name(), shown)
        if crossed:
            message += " Conté lo que hay dentro de: %s; si esos datos cambian, dime «actualiza el dashboard»." % ", ".join(
                r[0].name() for r in crossed)
        message += wada_note
        return _done(lay, name, message, export, format, single_pdf, folder, len(pages) if paged else 1,
                     {"kpis": [x[0] for x in kpis], "charts": [p[0] for p in panels]}) if paged else \
            _single(lay, name, message, export, format, folder, kpis, panels)

    def _single(lay, name, message, export, format, folder, kpis, panels):
        out = {"layout": name, "pages": 1, "kpis": [x[0] for x in kpis], "charts": [p[0] for p in panels]}
        if export:
            args = {"layout": name, "format": format or "pdf"}
            if folder:
                os.makedirs(folder, exist_ok=True)
                args["path"] = os.path.join(folder, A.file_name(name) + "." + (format or "pdf"))
            made = reg.execute("export_layout", args)
            message += " " + made["message"]
            out["path"] = made.get("path")
        try:
            qtools.iface.openLayoutDesigner(lay)
        except Exception:  # noqa: BLE001
            pass
        out["message"] = message
        return out

    return reg


def _width(text, size, st):
    """Ancho aproximado en mm de un renglón."""
    kind = "serif" if st["title"] == "serif" else "sans"
    fm = QFontMetricsF(D.make_font(100, "Bold" if kind == "sans" else "DemiBold", kind))
    return fm.horizontalAdvance(text) / max(fm.height(), 1.0) * size * 0.3528 * 1.2


def _share(value, whole, lang, w):
    if not whole:
        return ""
    return "%s || %s" % (A.number_expression("%s / %r * 100" % (value, float(whole)), 1, lang, " %"), A.s(" " + w["total"]))


def _strip(lay, painted, rect, st, k, lang):
    """Simbología mínima del mapa: qué dato es, sus colores y los dos extremos."""
    label, colors, cuts = painted
    x, y, w, h = rect
    ink = D.text_format(6.8 * k, st["muted"], "Medium")
    D._text(lay, A.clip(label, int(w / (1.3 * k))), (x, y + 0.2 * k, w, 3.4 * k), ink, "Leyenda")
    kind = A.value_kind(label)
    dec = A.decimals_for(cuts, kind)
    low, high = (S.number(v, lang, dec) + _unit(kind) for v in (cuts[0], cuts[-1]))
    lw = max(len(low) * 1.35 * k, 5 * k)
    D._text(lay, low, (x, y + 4.0 * k, lw, 3.4 * k), ink, "Mínimo")
    cell = min(8.0 * k, (w - lw - len(high) * 1.4 * k - 4 * k) / max(len(colors), 1))
    for i, color in enumerate(colors):
        D._block(lay, (x + lw + 1.0 * k + i * cell, y + 4.4 * k, cell - 0.3 * k, 2.4 * k), color, "Color %d" % (i + 1))
    D._text(lay, high, (x + lw + 2.0 * k + cell * len(colors), y + 4.0 * k, len(high) * 1.7 * k + 4 * k, 3.4 * k), ink, "Máximo")


def _chart_kind(text):
    n = normalize(str(text or ""))
    for kind, words in (("linea", ("linea", "line", "evoluc", "tendenc", "trend", "ligne", "linha", "histor")),
                        ("dona", ("dona", "pastel", "pie", "donut", "pay", "circular", "rosca", "pizza", "camembert", "anillo", "secteur")),
                        ("ranking", ("ranking", "mas alt", "top", "lugar", "classement")),
                        ("categorias", ("categor", "tipo", "por clase")),
                        ("tabla", ("tabla", "table", "lista", "tabela", "tableau")),
                        ("barras", ("barra", "bar", "column", "compar", "grafic", "chart"))):
        if any(x in n for x in words):
            return kind
    return None


def _count(lyr, field, pages):
    i = lyr.fields().indexOf(field)
    counts = {}
    for f in pages:
        v = f.attribute(i)
        if not _is_null(v):
            counts[v] = counts.get(v, 0) + 1
    return sorted(counts.items(), key=lambda x: (-x[1], str(x[0])))


def _array(items, text=False):
    return "array(%s)" % ", ".join(A.s(x) if text else repr(x) for x in items)


def _panels(lyr, paged, pages, name_field, fields, chosen, kinds, years, info, kind_of, dec, category, crossed, data, here,
            where, lang, w, fixed):
    """[(título, función(ancho, alto, k, colores) → expresión)], hasta 4, sin repetir."""
    main = fields[0] if fields else None
    out, seen = [], set()

    def add(kind, title, build):
        if title not in seen and len(out) < 4:
            seen.add(title)
            out.append((title, build))

    def own(f):                         # el dato de la página, o el de toda la capa
        if paged:
            return A.q(f)
        total = A.value_kind(f, label_of(lyr, f)) == "total"
        return _aggregate(lyr, "sum" if total else "mean", A.q(f), where)

    def evolution():
        for base, items in years[:2 if "linea" in kinds else 1]:
            if chosen and not any(f in chosen for _y, f in items) and "linea" not in kinds:
                continue
            cols = [f for _y, f in items]
            first = label_of(lyr, cols[-1])
            theme = base if base and normalize(base) not in ("", "pob", "pop", "a") else \
                {"en": "population", "pt": "população"}.get(lang, "población") if normalize(base) in ("pob", "pop") else first
            vals = [v for f in cols for v in _values(lyr, f).values()]
            kind = A.value_kind(cols[-1], first)
            d, unit = A.decimals_for(vals, kind), _unit(kind)
            theme = theme.lower() if theme.isupper() and len(theme) > 5 or theme.istitle() else theme
            add("linea", w["evolution"] % theme, lambda cw, ch, k, look, cols=cols, items=items, d=d, unit=unit: A.line(
                [str(y) for y, _f in items], "array(%s)" % ", ".join(own(f) for f in cols), cw, ch, k, look, d, lang, unit))

    def parts():
        found = A.parts_of_whole(info)
        same = [f for f in chosen if kind_of[f] != "mean"]
        if "dona" in kinds and 2 <= len(same) <= 6:
            title, cols = w["compare"], same
        elif found:
            title, cols = w[found[0]], found[1]
        else:
            return False
        add("dona", title, lambda cw, ch, k, look: A.donut(_array([label_of(lyr, f) for f in cols], True), "array(%s)" % ", ".join(
            own(f) for f in cols), cw, ch, k, look, 0, lang))
        return True

    def compare():
        same = [f for f in fields if kind_of[f] == kind_of[main]] if main else []
        if len(same) < 2:
            return False
        unit, d = _unit(kind_of[main]), max(dec[f] for f in same)
        add("barras", w["compare"], lambda cw, ch, k, look: A.bars(_array([label_of(lyr, f) for f in same], True), "array(%s)" % ", ".join(
            own(f) for f in same), cw, ch, k, look, d, lang, unit))
        return True

    def ranking(f=None):
        f = f or main
        if not f or not name_field or lyr.featureCount() < 3:
            return False
        have = "%s is not null" % A.q(f) + (" and " + where if where else "")
        order = "-%s" % A.q(f)
        names = _aggregate(lyr, "array_agg", "coalesce(to_string(%s), '—')" % A.q(name_field), have, order)
        nums = _aggregate(lyr, "array_agg", A.q(f), have, order)
        unit = _unit(kind_of.get(f, "total"))

        def build(cw, ch, k, look):
            rows = A.rows_that_fit(ch, k)
            if not paged:
                return A.bars("array_slice(%s, 0, %d)" % (names, rows - 1), "array_slice(%s, 0, %d)" % (nums, rows - 1), cw, ch, k, look,
                              dec.get(f, 0), lang, unit, None, "to_string(@element + 1) || '. '")
            ids = _aggregate(lyr, "array_agg", "$id", have, order)
            # los primeros y, si la entidad de la página no está entre ellos, ella en el último renglón
            seats = ("with_variable('p', array_find(%s, @atlas_featureid), with_variable('z', min(array_length(%s), %d), "
                     "if(@p < @z, generate_series(0, @z - 1), array_append(generate_series(0, @z - 2), @p))))" % (ids, ids, rows))
            pick = "with_variable('s', %s, array_foreach(@s, array_get(%s, @element)))"
            return "with_variable('r', %s, %s)" % (seats, A.bars(
                pick % ("@r", names), pick % ("@r", nums), cw, ch, k, look, dec.get(f, 0), lang, unit,
                "array_get(@r, @element) = @me", "to_string(array_get(@r, @element) + 1) || '. '").replace(
                    "'base64:' || to_base64(", "'base64:' || to_base64(with_variable('me', array_find(%s, @atlas_featureid), " % ids,
                    1) + ")")
        add("ranking", w["ranking"] % label_of(lyr, f), build)
        return True

    def measured():
        """Los más grandes o los más largos, cuando la capa no trae un número propio que comparar."""
        for title, names, nums, ids in fixed.values():
            if ids and paged:
                def build(cw, ch, k, look, names=names, nums=nums, ids=ids):
                    rows = A.rows_that_fit(ch, k)
                    order = "from_json(@owen_orden)"
                    seats = ("with_variable('p', array_find(map_get(%s, 'i'), @atlas_featureid), with_variable('z', %d, if(@p < @z, "
                             "generate_series(0, @z - 1), array_append(generate_series(0, @z - 2), @p))))" % (order, min(rows, len(ids))))
                    pick = "with_variable('o', map_get(" + order + ", '%s'), array_foreach(@r, array_get(@o, @element)))"
                    return "with_variable('r', %s, %s)" % (seats, A.bars(
                        pick % "n", pick % "v", cw, ch, k, look, A.decimals_for(nums), lang, "",
                        "array_get(map_get(%s, 'i'), array_get(@r, @element)) = @atlas_featureid" % order,
                        "to_string(array_get(@r, @element) + 1) || '. '"))
                data["owen_orden"] = {"n": names, "v": nums, "i": ids}
            else:
                def build(cw, ch, k, look, names=names, nums=nums):
                    return A.bars(_array(names, True), _array(nums), cw, ch, k, look, A.decimals_for(nums), lang, "", None,
                                  "to_string(@element + 1) || '. '")
            add("ranking", w["ranking"] % title, build)
        return bool(fixed)

    def categories(force=False):
        made = False
        if category and not paged:
            rows = _count(lyr, category, pages)
            if len(rows) > 1 or force and rows:
                few = len(rows) <= 5
                names, nums = [str(a) for a, _b in rows], [b for _a, b in rows]
                title = w["by"] % (w["count"], label_of(lyr, category).lower())
                if few:
                    add("dona", title, lambda cw, ch, k, look: A.donut(_array(names, True), _array(nums), cw, ch, k, look, 0, lang))
                else:
                    add("barras", title, lambda cw, ch, k, look: A.bars(_array(names, True), _array(nums), cw, ch, k, look, 0, lang))
                made = True
        for rel, cat, _n, _v, var in crossed:
            if cat:
                rows = "coalesce(%s, array())" % here(var, "cat")
                add("barras", w["by"] % (rel.name(), label_of(rel, cat).lower()), lambda cw, ch, k, look, rows=rows: A.bars(
                    "array_foreach(%s, array_get(@element, 0))" % rows, "array_foreach(%s, array_get(@element, 1))" % rows, cw, ch, k,
                    look, 0, lang))
                made = True
        return made

    def lists(force=False):
        made = False
        for rel, _c, name, value, var in crossed:
            line = rel.geometryType() == QgsWkbTypes.LineGeometry
            if name and (value or line):
                rows = "coalesce(%s, array())" % here(var, "top")
                kind = "total" if line else A.value_kind(value, label_of(rel, value))
                head = "km" if line else label_of(rel, value)
                d = 1 if line else A.decimals_for([x[1] for r in data[var].values() for x in r.get("top", [])], kind)
                add("tabla", w["top"] % rel.name(), lambda cw, ch, k, look, rows=rows, d=d, kind=kind, head=head: A.table(
                    "array_foreach(%s, array_get(@element, 0))" % rows,
                    [("array_foreach(%s, array_get(@element, 1))" % rows, d, _unit(kind))], cw, ch, k, look, lang,
                    ("", head)))
                made = True
        if made and not force:
            return True
        if not made and force or not paged and name_field and main:
            if paged:                   # ficha de la entidad: cada dato en su renglón
                cols = [f for f in (chosen or A.numeric_fields(info))][:12]
                if not cols:
                    return False
                stats = {f: (A.decimals_for(_values(lyr, f).values(), A.value_kind(f, label_of(lyr, f))),
                             _unit(A.value_kind(f, label_of(lyr, f)))) for f in cols}
                text = "array(%s)" % ", ".join(A.number_expression(A.q(f), stats[f][0], lang, stats[f][1]) for f in cols)
                add("tabla", w["table"], lambda cw, ch, k, look: _sheet(cols, text, lyr, cw, ch, k, look, lang))
            elif name_field and main:
                order = "-%s" % A.q(main)
                have = "%s is not null" % A.q(main) + (" and " + where if where else "")
                cols = [f for f in fields][:2]
                add("tabla", w["top"] % label_of(lyr, main), lambda cw, ch, k, look: A.table(
                    _aggregate(lyr, "array_agg", "coalesce(to_string(%s), '—')" % A.q(name_field), have, order),
                    [(_aggregate(lyr, "array_agg", "coalesce(%s, 0)" % A.q(f), have, order), dec[f], _unit(kind_of[f])) for f in cols],
                    cw, ch, k, look, lang, [""] + [label_of(lyr, f) for f in cols]))
            made = True
        return made
    if kinds:
        for kind in dict.fromkeys(kinds):
            if kind == "linea":
                evolution() if years else ranking()
            elif kind == "dona":
                parts() or categories(True) or ranking() or measured()
            elif kind == "barras":
                compare() or categories(True) or ranking() or measured()
            elif kind == "ranking":
                ranking() or measured()
            elif kind == "categorias":
                categories(True) or ranking() or measured()
            elif kind == "tabla":
                lists(True)
        if "mas" not in kinds and (len(out) >= 2 or len(kinds) == 1 and out):
            return out
    if years:
        evolution()
    if paged:
        ranking() or measured()
        parts()
        lists()
        categories()
    else:
        categories()
        parts()
        measured() if fixed else ranking() if len(pages) <= 5000 else None
        if len(out) < 2:
            lists()
    if len(out) < 2:
        compare()
    return out


def _sheet(cols, values, lyr, cw, ch, k, look, lang):
    """Tabla «dato — valor» donde cada renglón trae su propio formato."""
    text = A.table(_array([label_of(lyr, f) for f in cols], True), [(values, 0, "")], cw, ch, k, look, lang)
    mine = A.number_expression("array_get(@c0, @element)", 0, lang, "")
    return text.replace(mine, "coalesce(to_string(array_get(@c0, @element)), '—')")
