"""Herramientas de diseño de impresión (layouts): tamaño de hoja, guías, crear y abrir."""

from qgis.core import (
    QgsLayoutGuide,
    QgsLayoutItemMap,
    QgsLayoutMeasurement,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsPrintLayout,
    QgsProject,
)
from qgis.PyQt.QtCore import Qt

from ..core.paper import EDGES, PAPER_SIZES, guide_positions, oriented, parse_orientation, parse_paper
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


def resolve_layout(name=None):
    layouts = _manager().printLayouts()
    if not layouts:
        raise ToolError("El proyecto no tiene layouts. Puedo crear uno con create_layout.")
    if not name:
        if len(layouts) == 1:
            return layouts[0]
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


def _page_size_mm(page):
    size = page.pageSize()
    return size.width(), size.height()


def layouts_context():
    lines = []
    for l in _manager().printLayouts():
        pages = l.pageCollection().pages()
        if pages:
            w, h = _page_size_mm(pages[0])
            lines.append("- layout '%s': %d página(s), %.1f x %.1f mm, %d guías" % (
                l.name(), len(pages), w, h, len(l.guides().guides())))
        else:
            lines.append("- layout '%s'" % l.name())
    return "\n".join(lines)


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
              [Param("offsets_mm", "array", "distancias desde el borde, p. ej. [2, 6]"),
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
        edges = [e for e in (edges or EDGES) if e in EDGES] or list(EDGES)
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
                           % (len(added), lay.name(), " y ".join("%g" % o for o in offsets), ", ".join(edges)),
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
        if name in layout_names():
            raise ToolError("Ya existe un layout llamado '%s'." % name)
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
        map_item.setExtent(qtools.iface.mapCanvas().extent())
        lay.addLayoutItem(map_item)
        _manager().addLayout(lay)
        qtools._push_undo("layout '%s'" % name, lambda: _manager().removeLayout(lay))
        try:
            qtools.iface.openLayoutDesigner(lay)
        except Exception:  # noqa: BLE001
            pass
        return {"message": "Creé el layout '%s' (%s %.1f x %.1f mm) con el mapa actual." % (name, parsed[0], w, h)}

    @reg.tool("open_layout", "Abre un layout en el diseñador de impresión.",
              [Param("layout", "string", "nombre del layout", required=False)], risk=RISK_VIEW)
    def open_layout(layout=None):
        lay = resolve_layout(layout)
        qtools.iface.openLayoutDesigner(lay)
        return {"message": "Abrí el layout '%s'." % lay.name()}

    return reg
