"""Lienzos (vistas de mapa): el principal y las vistas 2D extra (incluidas las de otros complementos)."""

from qgis.core import QgsProject
from qgis.gui import QgsMapCanvas
from qgis.PyQt.QtWidgets import QApplication, QDockWidget

from ..core.text import normalize, rank_candidates
from .registry import RISK_EDIT, RISK_VIEW, Param, ToolError


class CanvasTracker:
    """Recuerda el último lienzo que tuvo el foco (el «lienzo activo»)."""

    def __init__(self, iface):
        self.iface = iface
        self._last = None
        app = QApplication.instance()
        if app is not None:
            app.focusChanged.connect(self._on_focus)

    def _on_focus(self, _old, new):
        widget = new
        while widget is not None:
            if isinstance(widget, QgsMapCanvas):
                if not widget.property("owen_map"):      # la vista de otro mapa sólo se mira: se trabaja en el activo
                    self._last = widget
                return
            widget = widget.parentWidget()

    def canvases(self):
        found = []
        main = self.iface.mapCanvas()
        if main is not None:
            found.append(main)
        try:
            extra = list(self.iface.mapCanvases())
        except Exception:  # noqa: BLE001
            extra = []
        app = QApplication.instance()
        if app is not None:  # vistas creadas por otros complementos (MultiMap, etc.)
            extra += [w for w in app.allWidgets() if isinstance(w, QgsMapCanvas)]
        for c in extra:
            if c not in found:
                try:
                    c.isVisible()
                except RuntimeError:  # objeto ya destruido
                    continue
                found.append(c)
        return found

    def active(self):
        last = self._last
        try:
            if last is not None and last.isVisible() and last in self.canvases():
                return last
        except RuntimeError:
            self._last = None
        return self.iface.mapCanvas()

    def name(self, canvas):
        if canvas is self.iface.mapCanvas():
            return "Mapa principal"
        widget = canvas.parentWidget()
        if canvas.property("owen_map"):
            info = getattr(widget, "map_info", None)
            return info["name"] if info else "Vista de mapa"
        while widget is not None:
            if isinstance(widget, QDockWidget) and widget.windowTitle():
                return widget.windowTitle()
            widget = widget.parentWidget()
        return canvas.objectName() or "Vista de mapa"

    def dock(self, canvas):
        widget = canvas.parentWidget()
        while widget is not None:
            if isinstance(widget, QDockWidget):
                return widget
            widget = widget.parentWidget()
        return None

    def resolve(self, ref=None):
        canvases = self.canvases()
        if not ref or normalize(ref) in ("activo", "activa", "actual", "este", "este lienzo", "lienzo activo"):
            return self.active()
        if normalize(ref) in ("principal", "mapa principal", "lienzo principal"):
            return self.iface.mapCanvas()
        names = {self.name(c): c for c in canvases}
        for n, c in names.items():
            if normalize(n) == normalize(ref):
                return c
        ranked = rank_candidates(ref, list(names), threshold=0.6, limit=1)
        if ranked:
            return names[ranked[0][0]]
        raise ToolError("No encontré el lienzo '%s'. Lienzos: %s" % (ref, ", ".join(names)))

    def describe(self, canvas):
        active = canvas is self.active()
        layers = [l.name() for l in canvas.layers()]
        return {"name": self.name(canvas), "active": active, "main": canvas is self.iface.mapCanvas(),
                "crs": canvas.mapSettings().destinationCrs().authid(), "scale": round(canvas.scale()),
                "theme": canvas.theme() or None, "visible_layers": layers}


def register(qtools):
    reg = qtools.registry
    tracker = qtools.canvases

    @reg.tool("list_map_views",
              "Lista los lienzos (vistas de mapa) abiertos: nombre, cuál está activo, SRC, escala, tema y capas visibles.")
    def list_map_views():
        return {"views": [tracker.describe(c) for c in tracker.canvases()]}

    @reg.tool("rename_map_view", "Cambia el nombre (título) de un lienzo / vista de mapa extra.",
              [Param("new_name", "string", "nuevo nombre"),
               Param("view", "string", "nombre del lienzo (por defecto el activo)", required=False)], risk=RISK_EDIT)
    def rename_map_view(new_name, view=None):
        canvas = tracker.resolve(view)
        dock = tracker.dock(canvas)
        if dock is None:
            raise ToolError("El lienzo principal de QGIS no tiene título editable; sólo las vistas de mapa extra.")
        old = dock.windowTitle()
        dock.setWindowTitle(new_name)
        qtools._push_undo("nombre del lienzo '%s'" % new_name, lambda: dock.setWindowTitle(old))
        return {"message": "Lienzo '%s' renombrado a '%s'." % (old, new_name)}

    @reg.tool("set_map_view_scale", "Cambia la escala de un lienzo (p. ej. 50000 para 1:50,000).",
              [Param("scale", "number", "denominador de escala"),
               Param("view", "string", "nombre del lienzo (por defecto el activo)", required=False)],
              risk=RISK_VIEW)
    def set_map_view_scale(scale, view=None):
        canvas = tracker.resolve(view)
        from ..core.glide import gliding
        with gliding(canvas):
            canvas.zoomScale(float(scale))
        return {"message": "Lienzo '%s' a escala 1:%s." % (tracker.name(canvas), "{:,}".format(int(scale)))}

    return reg


def views_context(tracker):
    try:
        parts = []
        for c in tracker.canvases():
            d = tracker.describe(c)
            parts.append("'%s'%s (%d capas visibles)" % (d["name"], " [ACTIVO]" if d["active"] else "",
                                                         len(d["visible_layers"])))
        return "Lienzos (vistas de mapa): " + ", ".join(parts) if parts else ""
    except Exception:  # noqa: BLE001
        return ""
