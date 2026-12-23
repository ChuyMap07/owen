"""Herramientas de diseño de impresión (layouts): tamaño de hoja, guías, crear y abrir."""

import os
import re

from qgis.core import (
    QgsLayoutExporter,
    QgsLayoutGuide,
    QgsLayoutItemLabel,
    QgsLayoutItemLegend,
    QgsLayoutItemMap,
    QgsLayoutItemMapGrid,
    QgsLayoutItemPicture,
    QgsLayoutItemScaleBar,
    QgsLayoutMeasurement,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsPrintLayout,
    QgsProject,
)
from qgis.PyQt.QtCore import Qt

from ..core.paper import (
    ANCHORS,
    EDGES,
    PAPER_SIZES,
    anchor_position,
    guide_positions,
    oriented,
    parse_anchor,
    parse_orientation,
    parse_paper,
)
from ..core.text import normalize, rank_candidates
from .registry import RISK_EDIT, RISK_READ, RISK_VIEW, Param, ToolError


def _mm():
    try:
        from qgis.core import Qgis
        return Qgis.LayoutUnit.Millimeters
    except (ImportError, AttributeError):
        from qgis.core import QgsUnitTypes
        return QgsUnitTypes.LayoutMillimeters


def _qt_orientation(name):
    attr = "Horizontal" if name == "horizontal" else "Vertical"
    value = getattr(Qt, attr, None)
    return value if value is not None else getattr(Qt.Orientation, attr)


def _manager():
    return QgsProject.instance().layoutManager()


def layout_names():
    return [l.name() for l in _manager().printLayouts()]


_PREFERRED = [None]  # layout del diseñador desde el que se está chateando
_LAST_CREATED = [None]   # nombre del último layout que creó Owen (los pasos siguientes del plan van ahí)


def set_preferred(layout):
    _PREFERRED[0] = layout


def last_created():
    """Nombre del último layout que creó Owen, o None."""
    return _LAST_CREATED[0]


def _open_layout():
    """Layout del único diseñador abierto (o del que está al frente)."""
    try:
        from qgis.utils import iface
        windows = [d for d in iface.openLayoutDesigners() if d.window().isVisible()]
        front = [d for d in windows if d.window().isActiveWindow()] or windows
        return front[0].masterLayout() if len(front) == 1 else None
    except Exception:  # noqa: BLE001 - sin interfaz
        return None


def resolve_layout(name=None):
    """El layout pedido, con el mapa donde se hizo activo (si el proyecto tiene varios, sus capas están en ése)."""
    layout = _find_layout(name)
    from ..core import maps
    if not maps.focus_layout(layout):
        raise ToolError("El layout '%s' es de otro mapa y no pude cambiar a él: hay capas en edición. Guarda o descarta "
                        "los cambios." % layout.name())
    return layout


def _find_layout(name=None):
    layouts = _manager().printLayouts()
    if not layouts:
        raise ToolError("El proyecto no tiene layouts. Puedo crear uno con create_layout.")
    if not name and _PREFERRED[0] is not None and _PREFERRED[0] in layouts:
        return _PREFERRED[0]
    if not name:
        if len(layouts) == 1:
            return layouts[0]
        shown = _open_layout()              # el que la persona está viendo en el diseñador
        if shown is not None and shown in layouts:
            return shown
        last = [l for l in layouts if _LAST_CREATED[0] and l.name() == _LAST_CREATED[0]]
        if last:
            return last[0]
        raise ToolError("Hay varios layouts: %s. ¿Cuál?" % ", ".join(l.name() for l in layouts))
    for l in layouts:
        if normalize(l.name()) == normalize(name):
            return l
    ranked = rank_candidates(name, [l.name() for l in layouts], threshold=0.6, limit=3)
    if ranked:
        return next(l for l in layouts if l.name() == ranked[0][0])
    if len(layouts) == 1 and normalize(name) in ("layout", "mi layout", "diseno", "composicion", "hoja", "mapa"):
        return layouts[0]
    raise ToolError("No encontré el layout '%s'. Layouts: %s" % (name, ", ".join(l.name() for l in layouts)))


_KIND_WORDS = {
    "map": ("mapa", "map", "marco"), "legend": ("leyenda", "legend", "simbologia"),
    "scalebar": ("escala", "scale"), "north": ("norte", "flecha", "north", "rosa"),
    "label": ("titulo", "texto", "etiqueta", "label", "title", "subtitulo", "fuente", "autor"),
    "picture": ("imagen", "logo", "picture", "foto"),
    "shape": ("forma", "rectangulo", "recuadro", "elipse", "circulo", "triangulo", "shape", "figura"),
    "line": ("linea", "flecha", "line", "arrow"),
}


def _item_kind(item):
    if isinstance(item, QgsLayoutItemMap):
        return "map"
    if isinstance(item, QgsLayoutItemLegend):
        return "legend"
    if isinstance(item, QgsLayoutItemScaleBar):
        return "scalebar"
    if isinstance(item, QgsLayoutItemLabel):
        return "label"
    if type(item).__name__ == "QgsLayoutItemShape":
        return "shape"
    if type(item).__name__ == "QgsLayoutItemPolyline":
        return "line"
    if isinstance(item, QgsLayoutItemPicture):
        return "north" if "norte" in normalize(item.id()) or "north" in item.picturePath().lower() else "picture"
    return "other"


def _items(lay):
    from qgis.core import QgsLayoutItem, QgsLayoutItemPage
    return [i for i in lay.items() if isinstance(i, QgsLayoutItem) and not isinstance(i, QgsLayoutItemPage)]


def _by_role(lay, items, n):
    """Elementos que no se distinguen por su tipo: título, subtítulo, fuente, créditos, mapa de ubicación."""
    import re as _re
    if _re.search(r"ubicacion|localizacion|locator|inset|croquis", n):
        maps = sorted((i for i in items if _item_kind(i) == "map"),
                      key=lambda i: i.sizeWithUnits().width() * i.sizeWithUnits().height())
        named = [i for i in maps if _re.search(r"ubicacion|localizacion", normalize(i.id()))]
        if named or len(maps) > 1:
            return (named or maps)[0]
        raise ToolError("El layout '%s' no tiene mapa de ubicación." % lay.name())
    if "escala numerica" in n:
        return next((i for i in items if normalize(i.id()) == "escala numerica"), None)
    role = "subtitulo" if "subtitul" in n or "subtitle" in n else "titulo" if "titul" in n or "title" in n else \
        "creditos" if _re.search(r"\b(?:autor|creditos?|fecha)\b", n) else \
        "fuente" if _re.search(r"\bfuente\b", n) else None
    if role is None:
        return None
    from .layout_edit_tools import find_role
    found = find_role(lay, role)
    if found is None and role != "titulo":
        raise ToolError("El layout '%s' no tiene %s." % (lay.name(), {"subtitulo": "subtítulo", "fuente": "fuente",
                                                                       "creditos": "autor ni fecha"}[role]))
    return found


def resolve_item(lay, ref=None, kind=None):
    items = _items(lay)
    if ref:
        for i in items:
            if i.id() and normalize(i.id()) == normalize(ref):
                return i
        n = normalize(ref)
        special = _by_role(lay, items, n)
        if special is not None:
            return special
        for k, words in _KIND_WORDS.items():
            if any(w in n for w in words):
                kind = k
                break
        else:
            ranked = rank_candidates(ref, [i.id() for i in items if i.id()], threshold=0.6, limit=1)
            if ranked:
                return next(i for i in items if i.id() == ranked[0][0])
    if kind:
        matches = [i for i in items if _item_kind(i) == kind]
        if kind == "map":                   # el mapa principal es el más grande, no el de ubicación
            matches.sort(key=lambda i: -i.sizeWithUnits().width() * i.sizeWithUnits().height())
        if matches:
            return matches[0]
    raise ToolError("No encontré el elemento '%s' en '%s'. Elementos: %s"
                    % (ref or kind, lay.name(), ", ".join("%s (%s)" % (i.id() or "?", _item_kind(i)) for i in items)
                       or "ninguno"))


def _place(lay, item, w, h, anchor=None, x_mm=None, y_mm=None, default_anchor="centro"):
    pw, ph = _page_size_mm(lay.pageCollection().pages()[0])
    if x_mm is None or y_mm is None:
        x_mm, y_mm = anchor_position(pw, ph, w, h, parse_anchor(anchor) or default_anchor)
    item.attemptMove(QgsLayoutPoint(float(x_mm), float(y_mm), _mm()))
    item.attemptResize(QgsLayoutSize(float(w), float(h), _mm()))


def _fit_legend(lay, legend):
    """Calcula el tamaño real de una leyenda recién creada.

    QGIS sólo lo calcula al dibujarla: antes mide 0 x 0 y se coloca mal (p. ej. fuera de la hoja por abajo).
    Un render diminuto de la página basta para que adjustBoxSize() funcione.
    """
    legend.adjustBoxSize()
    size = legend.sizeWithUnits()
    if size.width() > 1 and size.height() > 1:
        return
    try:
        from qgis.PyQt.QtCore import QSize
        page = max(0, legend.page()) if hasattr(legend, "page") else 0
        QgsLayoutExporter(lay).renderPageToImage(page, QSize(16, 16))
    except Exception:  # noqa: BLE001 - si no se puede, se queda con el tamaño que tenga
        return
    legend.adjustBoxSize()


def _add_item(qtools, lay, item, desc):
    lay.addLayoutItem(item)
    lay.refresh()
    qtools._push_undo("%s en '%s'" % (desc, lay.name()), lambda: lay.removeLayoutItem(item))


def _map_of(lay, ref=None):
    return resolve_item(lay, ref, "map") if ref else resolve_item(lay, None, "map")


def _page_size_mm(page):
    size = page.pageSize()
    return size.width(), size.height()


def layouts_context():
    lines = []
    for l in _manager().printLayouts():
        pages = l.pageCollection().pages()
        if pages:
            w, h = _page_size_mm(pages[0])
            from .atlas_series_tools import stored
            kind = "dashboard" if stored(l)[0] == "create_dashboard" else "atlas" if l.atlas().enabled() else ""
            extra = ", %s%s" % (kind, " de %d páginas" % l.atlas().count() if l.atlas().enabled() else "") if kind else ""
            lines.append("- layout '%s': %d página(s), %.1f x %.1f mm, %d guías%s" % (
                l.name(), len(pages), w, h, len(l.guides().guides()), extra))
        else:
            lines.append("- layout '%s'" % l.name())
    return "\n".join(lines)


def _item_info(i):
    p, z = i.positionWithUnits(), i.sizeWithUnits()
    entry = {"id": i.id(), "kind": _item_kind(i), "x_mm": round(p.x(), 1), "y_mm": round(p.y(), 1),
             "w_mm": round(z.width(), 1), "h_mm": round(z.height(), 1)}
    if isinstance(i, QgsLayoutItemLabel):
        entry["text"] = i.text()[:80]
    if isinstance(i, QgsLayoutItemMap):
        import math
        scale = i.scale()
        if scale and math.isfinite(scale):
            entry["scale"] = round(scale)
    return entry


def designer_context_for(lay):
    """Texto de contexto cuando el chat vive en el diseñador de `lay` (lanza RuntimeError si se borró)."""
    from ..core.designer import designer_context
    pages = lay.pageCollection().pages()
    w, h = _page_size_mm(pages[0]) if pages else (None, None)
    return designer_context(lay.name(), w, h, [_item_info(i) for i in _items(lay)])


def register(qtools):
    reg = qtools.registry
    sizes = ", ".join(PAPER_SIZES)

    @reg.tool("list_layouts", "Lista los layouts (diseños de impresión) con tamaño de página y guías.")
    def list_layouts():
        out = []
        for l in _manager().printLayouts():
            pages = l.pageCollection().pages()
            w, h = _page_size_mm(pages[0]) if pages else (None, None)
            out.append({"name": l.name(), "pages": len(pages), "width_mm": w, "height_mm": h,
                        "guides": len(l.guides().guides())})
        return {"layouts": out}

    @reg.tool("set_layout_page_size",
              "Cambia el tamaño de hoja de todas las páginas de un layout. Tamaños: %s; o width_mm/height_mm." % sizes,
              [Param("layout", "string", "nombre del layout (opcional si sólo hay uno)", required=False),
               Param("size", "string", "carta, oficio, A4…", required=False),
               Param("orientation", "string", "vertical|horizontal (por defecto la actual)", required=False),
               Param("width_mm", "number", "ancho personalizado", required=False),
               Param("height_mm", "number", "alto personalizado", required=False)], risk=RISK_EDIT)
    def set_layout_page_size(layout=None, size=None, orientation=None, width_mm=None, height_mm=None):
        lay = resolve_layout(layout)
        pages = lay.pageCollection().pages()
        if not pages:
            raise ToolError("El layout no tiene páginas.")
        if size:
            parsed = parse_paper(size)
            if not parsed:
                raise ToolError("No conozco el tamaño '%s'. Usa: %s, o width_mm/height_mm." % (size, sizes))
            label, dims = parsed
        elif width_mm and height_mm:
            label, dims = "personalizado", (float(width_mm), float(height_mm))
        else:
            raise ToolError("Indica 'size' (p. ej. carta) o width_mm y height_mm.")
        cur_w, cur_h = _page_size_mm(pages[0])
        orient = parse_orientation(orientation) or ("horizontal" if cur_w > cur_h else "vertical")
        w, h = oriented(dims, orient) if size else dims
        previous = [(p, p.pageSize()) for p in pages]
        for p in pages:
            p.setPageSize(QgsLayoutSize(w, h, _mm()))
        lay.refresh()
        qtools._push_undo("tamaño de hoja de '%s'" % lay.name(),
                          lambda: [p.setPageSize(s) for p, s in previous])
        return {"message": "Layout '%s': hoja %s %s (%.1f x %.1f mm) en %d página(s)."
                           % (lay.name(), label, orient, w, h, len(pages)), "width_mm": w, "height_mm": h}

    @reg.tool("add_layout_guides",
              "Añade líneas guía a un layout a ciertas distancias (mm) de los bordes de cada página.",
              [Param("offsets_mm", "array", "distancias desde el borde EN MILÍMETROS, p. ej. [2, 6]; "
                                                "convierte centímetros: 1 cm = 10 mm"),
               Param("layout", "string", "nombre del layout (opcional si sólo hay uno)", required=False),
               Param("edges", "array", "bordes: top, bottom, left, right (por defecto todos)", required=False),
               Param("clear_existing", "boolean", "borrar guías previas", required=False, default=False)],
              risk=RISK_EDIT)
    def add_layout_guides(offsets_mm, layout=None, edges=None, clear_existing=False):
        lay = resolve_layout(layout)
        try:
            offsets = [float(o) for o in offsets_mm]
        except (TypeError, ValueError):
            raise ToolError("offsets_mm debe ser una lista de números en mm.")
        aliases = {"arriba": "top", "superior": "top", "abajo": "bottom", "inferior": "bottom",
                   "izquierda": "left", "derecha": "right"}
        edges = [aliases.get(normalize(str(e)), str(e).lower()) for e in (edges or EDGES)]
        edges = [e for e in edges if e in EDGES] or list(EDGES)  # «all», «todos»… = todos los bordes
        collection = lay.guides()
        removed = []
        if clear_existing:
            for g in list(collection.guides()):
                removed.append((g.orientation(), g.position(), g.page()))
                collection.removeGuide(g)
        added = []
        for page_index, page in enumerate(lay.pageCollection().pages()):
            w, h = _page_size_mm(page)
            for orient, pos in guide_positions(w, h, offsets, edges):
                guide = QgsLayoutGuide(_qt_orientation(orient), QgsLayoutMeasurement(pos, _mm()), page)
                collection.addGuide(guide)
                added.append(guide)

        def undo():
            for g in added:
                collection.removeGuide(g)
            for orient, pos, page in removed:
                collection.addGuide(QgsLayoutGuide(orient, pos, page))

        qtools._push_undo("guías de '%s'" % lay.name(), undo)
        return {"message": "Añadí %d guías a '%s' a %s mm de los bordes (%s)."
                           % (len(added), lay.name(), " y ".join("%g" % o for o in offsets),
                              ", ".join({"top": "arriba", "bottom": "abajo", "left": "izquierda",
                                         "right": "derecha"}.get(e, e) for e in edges)),
                "guides_added": len(added)}

    @reg.tool("create_layout",
              "Crea un layout nuevo con un mapa del extent actual y lo abre. Tamaños: %s." % sizes,
              [Param("name", "string", "nombre del layout"),
               Param("size", "string", "tamaño de hoja", required=False, default="carta"),
               Param("orientation", "string", "vertical|horizontal", required=False, default="horizontal"),
               Param("margin_mm", "number", "margen alrededor del mapa", required=False, default=10)],
              risk=RISK_EDIT)
    def create_layout(name, size="carta", orientation="horizontal", margin_mm=10):
        project = QgsProject.instance()
        note = ""
        if name in layout_names():      # no se pisa el que ya existe: «Mapa» → «Mapa 2»
            base, i = name, 2
            while "%s %d" % (base, i) in layout_names():
                i += 1
            name = "%s %d" % (base, i)
            note = " (ya había uno llamado '%s')" % base
        parsed = parse_paper(size)
        if not parsed:
            raise ToolError("No conozco el tamaño '%s'. Usa: %s." % (size, sizes))
        w, h = oriented(parsed[1], parse_orientation(orientation) or "horizontal")
        lay = QgsPrintLayout(project)
        lay.initializeDefaults()
        lay.setName(name)
        lay.pageCollection().pages()[0].setPageSize(QgsLayoutSize(w, h, _mm()))
        m = float(margin_mm or 0)
        map_item = QgsLayoutItemMap(lay)
        map_item.attemptMove(QgsLayoutPoint(m, m, _mm()))
        map_item.attemptResize(QgsLayoutSize(w - 2 * m, h - 2 * m, _mm()))
        extent = qtools.active_canvas().extent()
        if extent.isEmpty() or not extent.isFinite():
            from qgis.core import QgsCoordinateTransform
            extent = None
            for lyr in QgsProject.instance().mapLayers().values():
                xf = QgsCoordinateTransform(lyr.crs(), QgsProject.instance().crs(), QgsProject.instance())
                bb = xf.transformBoundingBox(lyr.extent())
                if extent is None:
                    extent = bb
                else:
                    extent.combineExtentWith(bb)
        if extent is not None and not extent.isEmpty():
            # QGIS 3.28 deja el mapa en blanco si zoomToExtent se usa antes de tener una extensión;
            # setExtent cambia el alto del marco (se salía de la hoja), por eso se vuelve a medir
            map_item.setExtent(extent)
            map_item.attemptResize(QgsLayoutSize(w - 2 * m, h - 2 * m, _mm()))
            map_item.zoomToExtent(extent)
        lay.addLayoutItem(map_item)
        _manager().addLayout(lay)
        _LAST_CREATED[0] = name
        qtools._push_undo("layout '%s'" % name, lambda: _manager().removeLayout(lay))
        try:
            qtools.iface.openLayoutDesigner(lay)
        except Exception:  # noqa: BLE001
            pass
        return {"message": "Creé el layout '%s'%s (%s %.1f x %.1f mm) con el mapa actual." % (
            name, note, parsed[0], w, h)}

    @reg.tool("open_layout", "Abre un layout en el diseñador de impresión.",
              [Param("layout", "string", "nombre del layout", required=False)], risk=RISK_VIEW)
    def open_layout(layout=None):
        lay = resolve_layout(layout)
        qtools.iface.openLayoutDesigner(lay)
        return {"message": "Abrí el layout '%s'." % lay.name()}

    pos_params = [Param("position", "string", "arriba-izquierda, abajo-derecha, arriba-centro… (o x_mm/y_mm)",
                        required=False),
                  Param("x_mm", "number", "x desde la izquierda", required=False),
                  Param("y_mm", "number", "y desde arriba", required=False)]
    lay_param = Param("layout", "string", "nombre del layout (opcional si sólo hay uno)", required=False)

    @reg.tool("rename_layout", "Cambia el nombre de un layout.",
              [Param("new_name", "string", "nuevo nombre"), lay_param], risk=RISK_EDIT)
    def rename_layout(new_name, layout=None):
        lay = resolve_layout(layout)
        if new_name in layout_names():
            raise ToolError("Ya existe un layout llamado '%s'." % new_name)
        old = lay.name()
        lay.setName(new_name)
        qtools._push_undo("nombre del layout '%s'" % new_name, lambda: lay.setName(old))
        return {"message": "Layout '%s' renombrado a '%s'." % (old, new_name)}

    @reg.tool("duplicate_layout", "Duplica un layout con otro nombre.",
              [Param("new_name", "string", "nombre de la copia"), lay_param], risk=RISK_EDIT)
    def duplicate_layout(new_name, layout=None):
        lay = resolve_layout(layout)
        if new_name in layout_names():
            raise ToolError("Ya existe un layout llamado '%s'." % new_name)
        copy = _manager().duplicateLayout(lay, new_name)
        if copy is None:
            raise ToolError("No se pudo duplicar el layout.")
        qtools._push_undo("layout '%s'" % new_name, lambda: _manager().removeLayout(copy))
        return {"message": "Dupliqué '%s' como '%s'." % (lay.name(), new_name)}

    @reg.tool("delete_layout", "Elimina un layout del proyecto (se puede deshacer).", [lay_param], risk=RISK_EDIT)
    def delete_layout(layout=None):
        lay = resolve_layout(layout)
        backup = lay.clone()
        name = lay.name()
        _manager().removeLayout(lay)

        def undo():
            backup.setName(name)
            _manager().addLayout(backup)

        qtools._push_undo("layout eliminado '%s'" % name, undo)
        return {"message": "Eliminé el layout '%s'." % name}

    @reg.tool("list_layout_items", "Lista los elementos de un layout (mapas, leyenda, escala, textos…) con posición.",
              [lay_param])
    def list_layout_items(layout=None):
        lay = resolve_layout(layout)
        return {"layout": lay.name(), "items": [_item_info(i) for i in _items(lay)]}

    @reg.tool("add_layout_map", "Añade un mapa al layout con el extent actual del lienzo o de una capa.",
              [lay_param, Param("extent_layer", "string", "ajustar a esta capa", required=False),
               Param("width_mm", "number", "ancho (por defecto la página menos márgenes)", required=False),
               Param("height_mm", "number", "alto", required=False),
               Param("margin_mm", "number", "margen", required=False, default=10)] + pos_params, risk=RISK_EDIT)
    def add_layout_map(layout=None, extent_layer=None, width_mm=None, height_mm=None, margin_mm=10,
                       position=None, x_mm=None, y_mm=None):
        lay = resolve_layout(layout)
        pw, ph = _page_size_mm(lay.pageCollection().pages()[0])
        m = float(margin_mm or 0)
        w, h = float(width_mm or pw - 2 * m), float(height_mm or ph - 2 * m)
        item = QgsLayoutItemMap(lay)
        _place(lay, item, w, h, position, x_mm, y_mm, "centro")
        if extent_layer:
            lyr = qtools.resolve_layer(extent_layer)
            from qgis.core import QgsCoordinateTransform
            xf = QgsCoordinateTransform(lyr.crs(), QgsProject.instance().crs(), QgsProject.instance())
            item.zoomToExtent(xf.transformBoundingBox(lyr.extent()))
        else:
            item.zoomToExtent(qtools.active_canvas().extent())
        _add_item(qtools, lay, item, "mapa")
        return {"message": "Añadí un mapa (%.0f x %.0f mm) a '%s'." % (w, h, lay.name()), "item": item.id()}

    @reg.tool("set_layout_map", "Ajusta un mapa del layout: escala, extent de una capa (o de algunas de sus "
              "entidades: field+values o expression, como en find_features) o del lienzo actual.",
              [lay_param, Param("item", "string", "id del mapa (por defecto el primero)", required=False),
               Param("scale", "number", "escala, p. ej. 50000 para 1:50,000", required=False),
               Param("extent_layer", "string", "ajustar a esta capa", required=False),
               Param("field", "string", "campo para elegir entidades de extent_layer", required=False),
               Param("values", "array", "valores de ese campo (p. ej. [\"Jalisco\"])", required=False),
               Param("expression", "string", "o una expresión QGIS", required=False),
               Param("from_canvas", "boolean", "usar el extent del lienzo", required=False, default=False)],
              risk=RISK_EDIT, aliases={"layer": "extent_layer", "capa": "extent_layer", "escala": "scale"})
    def set_layout_map(layout=None, item=None, scale=None, extent_layer=None, field=None, values=None,
                       expression=None, from_canvas=False):
        lay = resolve_layout(layout)
        mp = _map_of(lay, item)
        prev = mp.extent()
        if extent_layer:
            lyr = qtools.resolve_layer(extent_layer)
            from qgis.core import QgsCoordinateTransform, QgsFeatureRequest
            rect = lyr.extent()
            if field or values or expression:
                expr = qtools.build_expression(lyr, field, values, expression)
                req = QgsFeatureRequest().setFilterExpression(expr)
                req.setNoAttributes()
                rect = None
                for f in lyr.getFeatures(req):
                    if f.hasGeometry():
                        bb = f.geometry().boundingBox()
                        if rect is None:
                            rect = bb
                        else:
                            rect.combineExtentWith(bb)
                if rect is None:
                    raise ToolError("Ninguna entidad de '%s' cumple %s." % (lyr.name(), expr))
                if rect.width() == 0 or rect.height() == 0:  # un punto: dar algo de margen
                    rect.grow(max(lyr.extent().width(), lyr.extent().height()) * 0.02 or 1.0)
                else:
                    rect.scale(1.1)
            xf = QgsCoordinateTransform(lyr.crs(), mp.crs(), QgsProject.instance())
            mp.zoomToExtent(xf.transformBoundingBox(rect))
        elif from_canvas:
            mp.zoomToExtent(qtools.active_canvas().extent())
        if scale:
            mp.setScale(float(scale))
        mp.refresh()
        qtools._push_undo("mapa de '%s'" % lay.name(), lambda: (mp.zoomToExtent(prev), mp.refresh()))
        return {"message": "Mapa ajustado (escala 1:%s)." % "{:,}".format(round(mp.scale()))}

    @reg.tool("add_layout_label", "Añade un texto o título al layout.",
              [Param("text", "string", "texto"), lay_param,
               Param("font_size", "number", "tamaño en puntos", required=False, default=16),
               Param("bold", "boolean", "negrita", required=False, default=True),
               Param("item_id", "string", "nombre del elemento (p. ej. 'Título')", required=False)] + pos_params,
              risk=RISK_EDIT)
    def add_layout_label(text, layout=None, font_size=16, bold=True, item_id=None, position=None, x_mm=None, y_mm=None):
        from .map_design_tools import text_format
        lay = resolve_layout(layout)
        label = QgsLayoutItemLabel(lay)
        label.setText(text)
        label.setTextFormat(text_format(float(font_size or 16), "#1B2A30", "Bold" if bold else "Normal"))
        center = getattr(Qt, "AlignHCenter", None)
        label.setHAlign(center if center is not None else Qt.AlignmentFlag.AlignHCenter)
        label.adjustSizeToText()
        size = label.sizeWithUnits()
        w = max(size.width(), len(text) * float(font_size or 16) * 0.22)
        _place(lay, label, w, max(size.height(), float(font_size or 16) * 0.5), position, x_mm, y_mm, "arriba-centro")
        if item_id:
            label.setId(item_id)
        _add_item(qtools, lay, label, "texto")
        return {"message": "Añadí el texto «%s» a '%s'." % (text[:40], lay.name())}

    @reg.tool("set_layout_label_text", "Cambia el texto de un título/etiqueta existente del layout.",
              [Param("text", "string", "nuevo texto"), lay_param,
               Param("item", "string", "id del texto (por defecto el primero)", required=False)], risk=RISK_EDIT)
    def set_layout_label_text(text, layout=None, item=None):
        lay = resolve_layout(layout)
        lbl = resolve_item(lay, item, "label") if item else resolve_item(lay, None, "label")
        prev = lbl.text()
        lbl.setText(text)
        lbl.refresh()
        qtools._push_undo("texto del layout", lambda: (lbl.setText(prev), lbl.refresh()))
        return {"message": "Texto cambiado a «%s»." % text[:40]}

    @reg.tool("add_layout_legend", "Añade una leyenda enlazada al mapa del layout.",
              [lay_param, Param("title", "string", "título de la leyenda", required=False, default="Simbología"),
               Param("layers", "array", "sólo estas capas (por defecto todas las visibles)", required=False)] + pos_params,
              risk=RISK_EDIT)
    def add_layout_legend(layout=None, title="Simbología", layers=None, position=None, x_mm=None, y_mm=None):
        lay = resolve_layout(layout)
        legend = QgsLayoutItemLegend(lay)
        legend.setTitle(title or "")
        try:
            legend.setLinkedMap(_map_of(lay))
        except ToolError:
            pass
        legend.setAutoUpdateModel(False)
        root = legend.model().rootGroup()
        root.removeAllChildren()
        if layers:
            for ref in layers:
                root.addLayer(qtools.resolve_layer(ref))
        else:   # como en cartografía: sólo lo que se ve en el mapa (capas encendidas), en el orden del panel
            for node in QgsProject.instance().layerTreeRoot().findLayers():
                if node.isVisible() and node.layer() is not None:
                    root.addLayer(node.layer())
        from .map_design_tools import legend_card
        legend_card(legend)
        lay.addLayoutItem(legend)
        _fit_legend(lay, legend)
        size = legend.sizeWithUnits()
        _place(lay, legend, size.width(), size.height(), position, x_mm, y_mm, "abajo-izquierda")
        lay.refresh()
        qtools._push_undo("leyenda en '%s'" % lay.name(), lambda: lay.removeLayoutItem(legend))
        return {"message": "Añadí una leyenda a '%s'." % lay.name()}

    @reg.tool("add_layout_scalebar", "Añade una barra de escala gráfica enlazada al mapa.",
              [lay_param, Param("units", "string", "km o m", required=False, default="km"),
               Param("style", "string", "Single Box, Double Box, Line Ticks Middle, Numeric", required=False,
                     default="Single Box")] + pos_params, risk=RISK_EDIT)
    def add_layout_scalebar(layout=None, units="km", style="Single Box", position=None, x_mm=None, y_mm=None):
        lay = resolve_layout(layout)
        bar = QgsLayoutItemScaleBar(lay)
        bar.setStyle(style or "Single Box")
        bar.setLinkedMap(_map_of(lay))
        km = normalize(units or "km").startswith("k")
        from ..core import norma
        from ..core.map_style import STYLES
        from .map_design_tools import style_scalebar
        style_scalebar(bar, STYLES["claro"], 1.0, km)       # applyDefaultSize cambiaba los km por metros
        seg = norma.bar_segment(0.055 * _map_of(lay).scale(), 2)
        bar.setNumberOfSegmentsLeft(0)
        bar.setNumberOfSegments(2)
        bar.setUnitsPerSegment(seg / 1000.0 if km else seg)
        lay.addLayoutItem(bar)
        size = bar.sizeWithUnits()
        _place(lay, bar, size.width(), size.height(), position, x_mm, y_mm, "abajo-derecha")
        lay.refresh()
        qtools._push_undo("escala en '%s'" % lay.name(), lambda: lay.removeLayoutItem(bar))
        return {"message": "Añadí una barra de escala (%s) a '%s'." % ("km" if km else "m", lay.name())}

    @reg.tool("add_layout_north_arrow", "Añade una flecha de norte al layout.",
              [lay_param, Param("size_mm", "number", "tamaño", required=False, default=15)] + pos_params,
              risk=RISK_EDIT)
    def add_layout_north_arrow(layout=None, size_mm=15, position=None, x_mm=None, y_mm=None):
        lay = resolve_layout(layout)
        from .map_design_tools import north_arrow
        try:
            linked = _map_of(lay)
        except ToolError:
            linked = None
        pic = north_arrow(lay, linked, "#1B2A30", "#A9B4B7")
        s = float(size_mm or 15)
        _place(lay, pic, s, s, position, x_mm, y_mm, "arriba-derecha")
        _add_item(qtools, lay, pic, "norte")
        return {"message": "Añadí la flecha de norte a '%s'." % lay.name()}

    @reg.tool("add_layout_shape",
              "Dibuja una forma en el layout: rectángulo, elipse/círculo, triángulo, línea o flecha. Con around_item "
              "dibuja un recuadro alrededor de un elemento (p. ej. la leyenda). Por defecto sin relleno y borde negro.",
              [Param("shape", "string", "rectangulo | elipse | circulo | triangulo | linea | flecha",
                     required=False, default="rectangulo"), lay_param,
               Param("width_mm", "number", "ancho", required=False, default=40),
               Param("height_mm", "number", "alto (en línea/flecha: 0 = horizontal)", required=False),
               Param("fill_color", "string", "relleno (nombre o #hex); vacío = sin relleno", required=False),
               Param("stroke_color", "string", "color del borde o de la línea", required=False, default="negro"),
               Param("stroke_width_mm", "number", "grosor del borde", required=False, default=0.5),
               Param("opacity", "number", "opacidad del relleno 0–1", required=False, default=1),
               Param("around_item", "string", "elemento a enmarcar: leyenda, mapa, título…", required=False),
               Param("margin_mm", "number", "separación del recuadro con around_item", required=False, default=2),
               Param("item_id", "string", "nombre del elemento", required=False)] + pos_params,
              risk=RISK_EDIT, aliases={"type": "shape", "forma": "shape", "color": "fill_color",
                                       "border_color": "stroke_color", "outline_color": "stroke_color"})
    def add_layout_shape(shape="rectangulo", layout=None, width_mm=40, height_mm=None, fill_color=None,
                         stroke_color="negro", stroke_width_mm=0.5, opacity=1, around_item=None, margin_mm=2,
                         item_id=None, position=None, x_mm=None, y_mm=None):
        from qgis.core import QgsFillSymbol, QgsLayoutItemPolyline, QgsLayoutItemShape, QgsLineSymbol
        from qgis.PyQt.QtCore import QPointF
        from qgis.PyQt.QtGui import QColor, QPolygonF
        from ..core.text import parse_color

        def color(value, alpha=1.0):
            hexa = parse_color(value) if value else None
            if value and not hexa:
                raise ToolError("No reconozco el color '%s'." % value)
            c = QColor(hexa or "#000000")
            c.setAlphaF(max(0.0, min(1.0, float(alpha if alpha is not None else 1))))
            return "%d,%d,%d,%d" % (c.red(), c.green(), c.blue(), c.alpha())

        lay = resolve_layout(layout)
        kind = normalize(shape or "rectangulo")
        kind = next((k for k, words in (("ellipse", ("elip", "circ", "ovalo", "redond")),
                                        ("triangle", ("triang",)), ("arrow", ("flecha", "arrow")),
                                        ("line", ("linea", "line", "raya")),
                                        ("rectangle", ("rect", "cuadr", "recuadro", "marco", "caja", "box")))
                     if any(w in kind for w in words)), None)
        if kind is None:
            raise ToolError("Forma no reconocida: '%s'. Usa rectangulo, elipse, circulo, triangulo, linea o flecha."
                            % shape)
        w = float(width_mm or 40)
        h = float(height_mm if height_mm is not None else (w if "circ" in normalize(shape or "") else
                                                           (0 if kind in ("line", "arrow") else w * 0.6)))
        target = None
        if around_item:
            target = resolve_item(lay, around_item)
            if isinstance(target, QgsLayoutItemLegend):
                _fit_legend(lay, target)
            target.refresh()
            p, z = target.positionWithUnits(), target.sizeWithUnits()
            m = float(margin_mm or 0)
            x_mm, y_mm, w, h = p.x() - m, p.y() - m, z.width() + 2 * m, z.height() + 2 * m
            kind = "rectangle" if kind in ("line", "arrow") else kind
        stroke = color(stroke_color or "negro")
        width_s = "%g" % float(stroke_width_mm if stroke_width_mm is not None else 0.5)
        if kind in ("line", "arrow"):
            pw, ph = _page_size_mm(lay.pageCollection().pages()[0])
            if x_mm is None or y_mm is None:
                x_mm, y_mm = anchor_position(pw, ph, w, max(h, 1), parse_anchor(position) or "centro")
            pts = QPolygonF([QPointF(float(x_mm), float(y_mm)), QPointF(float(x_mm) + w, float(y_mm) + h)])
            item = QgsLayoutItemPolyline(pts, lay)
            item.setSymbol(QgsLineSymbol.createSimple({"line_color": stroke, "line_width": width_s,
                                                       "line_width_unit": "MM", "capstyle": "round"}))
            if kind == "arrow":
                mode = getattr(QgsLayoutItemPolyline, "ArrowHead", None)
                if mode is None:
                    mode = QgsLayoutItemPolyline.MarkerMode.ArrowHead
                item.setEndMarker(mode)
                item.setArrowHeadWidth(max(2.0, float(width_s) * 6))
                item.setArrowHeadStrokeColor(QColor(*[int(v) for v in stroke.split(",")]))
                item.setArrowHeadFillColor(QColor(*[int(v) for v in stroke.split(",")]))
            _add_item(qtools, lay, item, "línea")
        else:
            item = QgsLayoutItemShape(lay)
            enum = getattr(QgsLayoutItemShape, "Shape", QgsLayoutItemShape)
            item.setShapeType({"rectangle": enum.Rectangle, "ellipse": enum.Ellipse,
                               "triangle": enum.Triangle}[kind])
            fill = color(fill_color, opacity) if fill_color else "0,0,0,0"
            item.setSymbol(QgsFillSymbol.createSimple({
                "color": fill, "style": "solid" if fill_color else "no", "outline_color": stroke,
                "outline_width": width_s, "outline_width_unit": "MM"}))
            _place(lay, item, w, max(h, 1.0), position, x_mm, y_mm, "centro")
            _add_item(qtools, lay, item, "forma")
            if target is not None and not isinstance(target, QgsLayoutItemMap):
                # El recuadro justo debajo del elemento que enmarca (para no taparlo).
                for _ in range(len(_items(lay))):
                    if item.zValue() < target.zValue() or not lay.lowerItem(item):
                        break
        names = {"rectangle": "rectángulo", "ellipse": "elipse", "triangle": "triángulo", "line": "línea",
                 "arrow": "flecha"}
        item.setId(item_id or ("Recuadro %s" % (target.id() or "") if target is not None else names[kind]).strip())
        lay.refresh()
        return {"message": "Añadí %s%s a '%s'." % (
            "un recuadro alrededor de '%s'" % (target.id() or _item_kind(target)) if target is not None
            else "un(a) " + names[kind], "" if target is not None else " de %.0f x %.0f mm" % (w, h), lay.name()),
            "item": item.id()}

    @reg.tool("add_layout_picture", "Añade una imagen o logo (png, jpg, svg) al layout.",
              [Param("path", "string", "ruta de la imagen"), lay_param,
               Param("width_mm", "number", "ancho", required=False, default=30),
               Param("height_mm", "number", "alto", required=False, default=20)] + pos_params, risk=RISK_EDIT)
    def add_layout_picture(path, layout=None, width_mm=30, height_mm=20, position=None, x_mm=None, y_mm=None):
        lay = resolve_layout(layout)
        path = os.path.expanduser(path)
        if not os.path.exists(path):
            raise ToolError("No existe la imagen '%s'." % path)
        pic = QgsLayoutItemPicture(lay)
        pic.setPicturePath(path)
        _place(lay, pic, width_mm or 30, height_mm or 20, position, x_mm, y_mm, "abajo-centro")
        _add_item(qtools, lay, pic, "imagen")
        return {"message": "Añadí la imagen a '%s'." % lay.name()}

    @reg.tool("add_map_grid",
              "Añade al mapa del layout una cuadrícula de coordenadas con buen diseño (marco cebra, coordenadas "
              "afuera, líneas finas). El intervalo se calcula solo si no lo indicas.",
              [lay_param, Param("interval", "number", "intervalo en unidades del mapa (grados o metros)",
                                required=False),
               Param("item", "string", "id del mapa", required=False),
               Param("style", "string", "lineas | cruces | sin_lineas (sólo marco)", required=False,
                     default="lineas"),
               Param("annotations", "boolean", "mostrar coordenadas", required=False, default=True)], risk=RISK_EDIT)
    def add_map_grid(interval=None, layout=None, item=None, style="lineas", annotations=True):
        from qgis.core import QgsTextFormat
        from qgis.PyQt.QtGui import QColor, QFont
        from ..core.paper import nice_interval

        def enum(group, name):
            value = getattr(QgsLayoutItemMapGrid, name, None)
            return value if value is not None else getattr(getattr(QgsLayoutItemMapGrid, group), name)

        lay = resolve_layout(layout)
        mp = _map_of(lay, item)
        ext = mp.extent()
        geographic = mp.crs().isGeographic()
        if not interval:
            interval = nice_interval(min(ext.width(), ext.height()), 4)
            if interval == 1.0 and not geographic and not ext.isEmpty():
                interval = nice_interval(max(ext.width(), ext.height()), 4)
        grid = QgsLayoutItemMapGrid("Cuadrícula", mp)
        grid.setIntervalX(float(interval))
        grid.setIntervalY(float(interval))
        st = normalize(style or "lineas")
        if "cruz" in st:
            grid.setStyle(enum("GridStyle", "Cross"))
            grid.setCrossLength(2.0)
        elif "sin" in st or "marco" in st:
            grid.setStyle(enum("GridStyle", "FrameAnnotationsOnly"))
        else:
            grid.setStyle(enum("GridStyle", "Solid"))
        try:
            grid.setGridLineColor(QColor(80, 80, 80, 110))
            grid.setGridLineWidth(0.15)
        except AttributeError:
            pass
        grid.setFrameStyle(enum("FrameStyle", "Zebra"))
        grid.setFrameWidth(1.6)
        grid.setAnnotationEnabled(bool(annotations))
        if annotations:
            grid.setAnnotationFormat(enum("AnnotationFormat", "DegreeMinute" if geographic else "Decimal"))
            grid.setAnnotationPrecision(0)
            grid.setAnnotationFrameDistance(1.2)
            fmt = QgsTextFormat()
            font = QFont()
            font.setPointSizeF(6.5)
            fmt.setFont(font)
            fmt.setSize(6.5)
            fmt.setColor(QColor(60, 60, 60))
            try:
                grid.setAnnotationTextFormat(fmt)
            except AttributeError:
                grid.setAnnotationFont(font)
            # Coordenadas verticales en los lados izquierdo y derecho (como en la cartografía impresa).
            try:
                vertical = enum("AnnotationDirection", "Vertical")
                for border in ("Left", "Right"):
                    grid.setAnnotationDirection(vertical, enum("BorderSide", border))
            except AttributeError:
                pass
        mp.grids().addGrid(grid)
        mp.refresh()
        lay.refresh()
        qtools._push_undo("cuadrícula", lambda: (mp.grids().removeGrid(grid.id()), mp.refresh()))
        unit = "°" if geographic else " m"
        return {"message": "Cuadrícula cada %g%s con marco cebra y coordenadas en el mapa de '%s'."
                           % (float(interval), unit, lay.name()), "interval": float(interval)}

    @reg.tool("move_layout_item", "Mueve o cambia de tamaño un elemento del layout (mapa, leyenda, escala, texto…). "
              "Para «más grande/más chico» usa scale_percent; para «en toda la hoja» usa fill_page.",
              [Param("item", "string", "id o tipo: mapa, leyenda, escala, norte, título"), lay_param,
               Param("width_mm", "number", "nuevo ancho", required=False),
               Param("height_mm", "number", "nuevo alto", required=False),
               Param("scale_percent", "number", "tamaño relativo: 150 = 50% más grande, 75 = más chico",
                     required=False),
               Param("fill_page", "boolean", "ocupar toda la hoja dejando un margen", required=False,
                     default=False),
               Param("margin_mm", "number", "margen para fill_page", required=False, default=10)] + pos_params,
              risk=RISK_EDIT, aliases={"element": "item", "elemento": "item", "percent": "scale_percent"})
    def move_layout_item(item, layout=None, width_mm=None, height_mm=None, scale_percent=None, fill_page=False,
                         margin_mm=10, position=None, x_mm=None, y_mm=None):
        lay = resolve_layout(layout)
        it = resolve_item(lay, item)
        prev_pos, prev_size = it.positionWithUnits(), it.sizeWithUnits()
        w = float(width_mm or prev_size.width())
        h = float(height_mm or prev_size.height())
        if fill_page:
            pw, ph = _page_size_mm(lay.pageCollection().pages()[0])
            m = float(margin_mm if margin_mm is not None else 10)
            w, h = pw - 2 * m, ph - 2 * m
            it.attemptResize(QgsLayoutSize(w, h, _mm()))
            it.attemptMove(QgsLayoutPoint(m, m, _mm()))
        elif scale_percent:
            f = float(scale_percent) / 100.0
            if not 0.05 <= f <= 10:
                raise ToolError("scale_percent fuera de rango (usa p. ej. 150 para 50% más grande).")
            w, h = prev_size.width() * f, prev_size.height() * f
            if position or (x_mm is not None and y_mm is not None):
                _place(lay, it, w, h, position, x_mm, y_mm)
            else:  # crecer desde el centro
                if isinstance(it, QgsLayoutItemLegend):
                    it.setResizeToContents(False)  # si no, la leyenda vuelve a su tamaño mínimo
                cx = prev_pos.x() + prev_size.width() / 2.0
                cy = prev_pos.y() + prev_size.height() / 2.0
                it.attemptResize(QgsLayoutSize(w, h, _mm()))
                real = it.sizeWithUnits()  # algunos elementos ajustan el tamaño pedido
                it.attemptMove(QgsLayoutPoint(max(0.0, cx - real.width() / 2.0), max(0.0, cy - real.height() / 2.0),
                                              _mm()))
        elif position or (x_mm is not None and y_mm is not None):
            _place(lay, it, w, h, position, x_mm, y_mm)
        else:
            it.attemptResize(QgsLayoutSize(w, h, _mm()))
        lay.refresh()
        qtools._push_undo("posición de '%s'" % (it.id() or item),
                          lambda: (it.attemptMove(prev_pos), it.attemptResize(prev_size)))
        return {"message": "Moví/ajusté '%s'." % (it.id() or _item_kind(it))}

    @reg.tool("remove_layout_item", "Quita un elemento del layout.",
              [Param("item", "string", "id o tipo"), lay_param], risk=RISK_EDIT)
    def remove_layout_item(item, layout=None):
        lay = resolve_layout(layout)
        it = resolve_item(lay, item)
        name = it.id() or _item_kind(it)
        from .layout_edit_tools import remove_items
        gone = [it]
        if _item_kind(it) == "scalebar":    # el mapa con diseño lleva también la escala escrita
            gone += [i for i in _items(lay) if normalize(i.id()) == "escala numerica" and
                     re.search(r"grafica|barra", normalize(item)) is None]
        qtools._push_undo("elemento '%s'" % name, remove_items(lay, gone))
        return {"message": "Quité '%s' del layout '%s'." % (name, lay.name())}

    @reg.tool("export_layout", "Exporta un layout a PDF, PNG, JPG o SVG.",
              [lay_param, Param("format", "string", "pdf | png | jpg | svg", required=False, default="pdf"),
               Param("path", "string", "ruta de salida (por defecto carpeta del proyecto o Documentos)",
                     required=False),
               Param("dpi", "integer", "resolución", required=False, default=300),
               Param("overwrite", "boolean", "sobrescribir si existe", required=False, default=False)], risk=RISK_EDIT)
    def export_layout(layout=None, format="pdf", path=None, dpi=300, overwrite=False):
        lay = resolve_layout(layout)
        fmt = normalize(format or "pdf").lstrip(".")
        if fmt not in ("pdf", "png", "jpg", "jpeg", "svg"):
            raise ToolError("Formato no soportado: %s" % format)
        if not path:
            folder = QgsProject.instance().homePath() or os.path.join(os.path.expanduser("~"), "Documents")
            if not os.path.isdir(folder):
                folder = os.path.expanduser("~")
            safe = re.sub(r"[^\w\- ]+", "_", lay.name()).strip() or "layout"
            path = os.path.join(folder, "%s.%s" % (safe, fmt))
            i = 2
            while os.path.exists(path) and not overwrite:   # sin ruta pedida no se pisa: «Mapa 2.pdf»
                path, i = os.path.join(folder, "%s %d.%s" % (safe, i, fmt)), i + 1
        path = os.path.expanduser(path)
        if os.path.exists(path) and not overwrite:
            raise ToolError("Ya existe '%s'. Pide sobrescribirlo o indica otro nombre." % path)
        exporter = QgsLayoutExporter(lay)
        if fmt == "pdf":
            settings = QgsLayoutExporter.PdfExportSettings()
            settings.dpi = float(dpi or 300)
            result = exporter.exportToPdf(path, settings)
        elif fmt == "svg":
            result = exporter.exportToSvg(path, QgsLayoutExporter.SvgExportSettings())
        else:
            settings = QgsLayoutExporter.ImageExportSettings()
            settings.dpi = float(dpi or 300)
            result = exporter.exportToImage(path, settings)
        success = getattr(QgsLayoutExporter, "Success", None)
        if success is None:
            success = QgsLayoutExporter.ExportResult.Success
        if result != success:
            raise ToolError("La exportación falló (código %s)." % result)
        return {"message": "Exporté '%s' a %s" % (lay.name(), path), "path": path}

    @reg.tool("remove_map_grid", "Quita la cuadrícula de coordenadas del mapa de un layout.",
              [Param("layout", "string", "nombre del layout (opcional si sólo hay uno)", required=False)], risk=RISK_EDIT)
    def remove_map_grid(layout=None):
        from .layout_edit_tools import snapshot
        lay = resolve_layout(layout)
        mp = _map_of(lay)
        grids = mp.grids().asList()
        if not grids:
            raise ToolError("El mapa de '%s' no tiene cuadrícula." % lay.name())
        undo = snapshot([mp])
        for g in grids:
            mp.grids().removeGrid(g.id())
        mp.refresh()
        qtools._push_undo("cuadrícula", lambda: (undo(), lay.refresh()))
        return {"message": "Quité la cuadrícula del mapa de '%s'." % lay.name()}

    return reg
