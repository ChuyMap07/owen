"""Lo que se dibuja en el diagrama: cajas (pasos), cápsulas (capas) y las curvas que las unen. Los datos vienen de core/diagram.py."""

import re

from qgis.PyQt.QtCore import QPointF, QRectF, Qt
from qgis.PyQt.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPainterPathStroker, QPen, QPolygonF
from qgis.PyQt.QtWidgets import QGraphicsItem

from ..core import diagram as D
from ..core.i18n import tr
from . import icons

_FLAG = QGraphicsItem.GraphicsItemFlag
_NO_PEN, _NO_BRUSH = Qt.PenStyle.NoPen, Qt.BrushStyle.NoBrush
_LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
_ELIDE = Qt.TextElideMode.ElideRight
PORT = 6.0

# Una rama por petición. El primero es el verde de Owen; se repiten después del sexto.
BRANCHES = {True: ("#34d399", "#60a5fa", "#c4a1ff", "#f6b26b", "#f28cb1", "#5fd4e0"),
            False: ("#059669", "#2563eb", "#7c3aed", "#c2650a", "#c0266d", "#0e7c8b")}
INPUT_BLUE = {True: "#60a5fa", False: "#2563eb"}

_ICONS = [(r"^(?:download_|load_)|_download", "download_icon"), (r"buffer|proximity|travel_time|viewshed", "buffer_icon"),
          (r"style|color|label|symbol|palette|heatmap|_map$|diagrams|opacity|conditional", "palette_icon"),
          (r"layout|atlas|design|dashboard|animation|practice|export_map", "page_icon"),
          (r"report|chart|statist|summar|pivot|climograph|profile|curve", "chart_icon"),
          (r"climate", "climate_icon"), (r"field|table|join|alias|duplicate|dms", "table_icon"), (r"select|filter|extract", "select_icon"),
          (r"slope|aspect|hillshade|contour|raster|flow|stream|basin|watershed|channel|interpol|triang|ndvi|index|image|dem|kernel|classif|terrain|flood",
           "wave_icon"), (r"site|geocode|near|point|centroid", "pin_icon"), (r"processing|algorithm|batch", "gear_icon")]


def tool_icon(tool):
    return getattr(icons, next((name for rx, name in _ICONS if re.search(rx, tool)), "layers_icon"))


def mix(a, b, k):
    """Color entre `a` (k = 0) y `b` (k = 1): tintes opacos que tapan las curvas que pasan por detrás."""
    a, b = QColor(a), QColor(b)
    return QColor(*[int(round(x + (y - x) * k)) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])])


def font(px, bold=False):
    f = QFont()
    f.setPixelSize(px)
    f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    return f


def title_of(box):
    """Nombre legible del paso; en un geoproceso, el del algoritmo."""
    if box["tool"] == "run_processing":
        from ..tools.diagram_fields import algorithm
        alg = algorithm(box["args"].get("algorithm"))
        return alg.displayName() if alg else str(box["args"].get("algorithm") or tr("Geoproceso"))
    from .chat_view import step_title
    return step_title(box["tool"], {})


def _plain(value):
    if isinstance(value, bool):
        return tr("sí") if value else tr("no")
    if isinstance(value, float):
        return "%g" % value
    if isinstance(value, (list, tuple)):
        return ", ".join(_plain(v) for v in value[:4]) + ("…" if len(value) > 4 else "")
    return str(value)


def summary_of(box):
    """Los datos que importan, sin las capas (ya se ven conectadas): «500 m», «campo: tipo · 5 clases»."""
    from .chat_view import ARG_LABELS
    args = dict(box["args"])
    if box["tool"] == "run_processing":
        args = dict(args.get("parameters") or {}, **({"output_name": args["output_name"]} if args.get("output_name") else {}))
    unit, out = args.pop("unit", None), []
    for key, value in args.items():
        values = value if isinstance(value, list) else [value]
        if value in (None, "", [], {}, False) or key in ("code", "sql", "algorithm") or isinstance(value, dict) or any(
                isinstance(v, str) and (D.REF.match(v) or v in box["inputs"]) or isinstance(v, (dict, list)) for v in values):
            continue
        label = tr(ARG_LABELS.get(key, key.replace("_", " ").lower()))
        if value is True:
            out.append(label)
        elif normal(key) == "distance":
            out.append("%s %s" % (_plain(value), unit or ("m" if box["tool"] != "run_processing" else "")))
        elif key in ("title", "text", "name", "output_name", "color", "ramp"):
            out.append(_plain(value))
        else:
            out.append("%s: %s" % (label, _plain(value)))
    return " · ".join(x.strip() for x in out)


def normal(key):
    return str(key).lower()


STATE_TEXT = {"offer": "Espera que aceptes el plan en el chat", "new": "Por ejecutar", "changed": "Cambió: vuelve a ejecutarla", "run": "Trabajando…",
              "ok": "Lista", "warn": "Revisa el resultado", "error": "No se pudo"}


class _Node(QGraphicsItem):
    """Base: se arrastra, se elige y tiene un punto a la derecha del que se jala para conectar."""

    def __init__(self, node, view, color):
        super().__init__()
        self.node, self.view, self.t, self.color = node, view, view.t, color
        self.w, self.h = node["w"], node["h"]
        self.setPos(node["x"], node["y"])
        self.setFlags(_FLAG.ItemIsMovable | _FLAG.ItemIsSelectable | _FLAG.ItemSendsGeometryChanges)
        self.setAcceptHoverEvents(True)
        self.setZValue(2)
        self.edges, self.hover, self.target = [], False, False

    def boundingRect(self):  # noqa: N802
        return QRectF(-4, -4, self.w + PORT + 10, self.h + 8)

    def shape(self):
        path = QPainterPath()
        path.addRect(QRectF(0, 0, self.w + PORT + 4, self.h))
        return path

    def left(self):
        return self.pos() + QPointF(0, self.h / 2.0)

    def right(self):
        return self.pos() + QPointF(self.w, self.h / 2.0)

    def gives(self):
        """¿Se puede jalar de aquí para conectarla con otra caja?"""
        return self.node["type"] in ("step", "layer", "layout")

    def on_port(self, pos):
        return self.gives() and pos.x() > self.w - 12

    def hoverMoveEvent(self, event):  # noqa: N802
        self.setCursor(Qt.CursorShape.CrossCursor if self.on_port(event.pos()) else Qt.CursorShape.PointingHandCursor)

    def hoverEnterEvent(self, _event):  # noqa: N802
        self.hover = True
        self.update()

    def hoverLeaveEvent(self, _event):  # noqa: N802
        self.hover = False
        self.update()

    def itemChange(self, change, value):  # noqa: N802
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            for e in self.edges:
                e.follow()
        return super().itemChange(change, value)

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.on_port(event.pos()):
            self.view.start_link(self)
            event.accept()
            return
        super().mousePressEvent(event)

    def port(self, p):
        if self.gives() and (self.hover or self.isSelected()):
            p.setPen(QPen(QColor(self.t["bg_base"]), 1.5))
            p.setBrush(QColor(self.color))
            p.drawEllipse(QPointF(self.w, self.h / 2.0), PORT, PORT)

    def outline(self, normal, width=1.0, dashed=False):
        if self.target or self.isSelected():
            return QPen(QColor(self.t["accent"]), 2.0)
        pen = QPen(QColor(self.t["border_strong"] if self.hover and not dashed else normal), width)
        if dashed:
            pen.setStyle(Qt.PenStyle.DashLine)
        return pen


class StepItem(_Node):
    """Un paso: icono, nombre, datos y cómo le fue."""

    def __init__(self, node, view, color):
        super().__init__(node, view, color)
        self.box = node["box"]
        self.title, self.sub = title_of(self.box), summary_of(self.box)
        state = self.box["state"]
        lines = [self.title, tr(STATE_TEXT[state]) + ((" · %.1f s" % self.box["seconds"]) if state == "ok" and self.box["seconds"] else "")]
        if self.sub:
            lines.insert(1, self.sub)
        if self.box["error"]:
            lines.append(self.box["error"][:600])
        self.setToolTip("\n".join(lines))

    def paint(self, p, _option, _widget=None):
        t, state = self.t, self.box["state"]
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(0, 0, self.w, self.h)
        p.setOpacity(0.8 if state == "offer" else 1.0)
        edge = {"error": t["danger"], "changed": t["warning"], "warn": t["warning"], "run": t["accent"]}.get(state, t["border_strong"])
        if state not in ("offer", "new"):                  # sombra suave: las cajas firmes se levantan del lienzo
            p.setPen(_NO_PEN)
            shade = QColor(0, 0, 0, 34 if t["dark"] else 10)
            p.setBrush(shade)
            for grow in (3, 2, 1):
                p.drawRoundedRect(r.adjusted(-grow + 1, 1, grow - 1, grow + 1), 11, 11)
        p.setPen(self.outline(edge, 1.4 if state in ("error", "changed", "warn", "run") else 1.0, state in ("offer", "new")))
        p.setBrush(QColor(t["bg_elevated"] if self.hover else t["bg_surface"]))
        p.drawRoundedRect(r, 10, 10)
        p.setPen(_NO_PEN)
        p.setBrush(mix(t["bg_surface"], self.color, 0.2))
        p.drawRoundedRect(QRectF(10, (self.h - 34) / 2.0, 34, 34), 9, 9)
        tool_icon(self.box["tool"])(self.color, 18).paint(p, QRectF(18, (self.h - 18) / 2.0, 18, 18).toRect())
        width = self.w - 54 - 26
        big, small = font(12, True), font(11)
        p.setFont(big)
        p.setPen(QColor(t["text_primary"]))
        lines = wrap(self.title, big, width, 2)
        y = (self.h - 16 * len(lines) - (15 if self.sub else 0)) / 2.0
        for line in lines:
            p.drawText(QRectF(54, y, width, 16), _LEFT, line)
            y += 16
        if self.sub:
            p.setFont(small)
            p.setPen(QColor(t["text_secondary"]))
            p.drawText(QRectF(54, y, self.w - 64, 15), _LEFT, QFontMetricsF(small).elidedText(self.sub, _ELIDE, self.w - 64))
        self.badge(p, state)
        p.setOpacity(1.0)
        self.port(p)

    def badge(self, p, state):
        t, c = self.t, QPointF(self.w - 15, 15)
        if state == "run":
            p.setPen(QPen(QColor(t["accent"]), 2.2))
            p.setBrush(_NO_BRUSH)
            p.drawArc(QRectF(c.x() - 6, c.y() - 6, 12, 12), -self.view.spin * 16, 250 * 16)
            return
        pic, color = {"ok": ("check_icon", t["accent_text"]), "error": ("close_icon", t["danger"]), "warn": ("alert_icon", t["warning"]),
                      "changed": ("refresh_icon", t["warning"])}.get(state, (None, None))
        if pic:
            getattr(icons, pic)(color, 14).paint(p, QRectF(c.x() - 7, c.y() - 7, 14, 14).toRect())


def wrap(text, f, width, lines):
    m, words, out = QFontMetricsF(f), text.split(), [""]
    for i, w in enumerate(words):
        test = (out[-1] + " " + w).strip()
        if m.horizontalAdvance(test) <= width or not out[-1]:
            out[-1] = test
        elif len(out) < lines:
            out.append(w)
        else:
            out[-1] = " ".join([out[-1]] + words[i:])
            break
    return [m.elidedText(x, _ELIDE, width) for x in out]


class PillItem(_Node):
    """Una capa (azul si ya estaba en el proyecto, del color de la petición si salió de un paso), un layout, un archivo o un hueco."""

    def __init__(self, node, view, color):
        kind = node["type"]
        start = kind == "layer" and node["key"].startswith("l")
        super().__init__(node, view, INPUT_BLUE[view.t["dark"]] if start else color)
        self.alive, name = True, node.get("name") or ""
        if kind == "layer" and node["layer"]:
            current = view.layer_name(node["layer"])
            self.alive, name = current is not None, current or name
        elif kind == "layer":
            name = tr("Resultado")
        elif kind == "hole":
            name = tr("Elige una capa")
        elif kind == "more":
            name = tr("%d capas más") % node["count"]
        elif kind == "file":
            name = re.split(r"[\\/]", name.rstrip("\\/"))[-1]
        self.name = name
        self.dashed = kind == "hole" or kind == "layer" and (not node["layer"] or not self.alive)
        self.setToolTip({"hole": tr("A este paso le falta una capa. Haz clic para elegirla."), "more": "\n".join(node.get("names", [])[:40]),
                         "file": node.get("name", "")}.get(kind, name if self.alive else tr("«%s» ya no está en el proyecto.") % name))

    def paint(self, p, _option, _widget=None):
        t, kind = self.t, self.node["type"]
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = QColor(t["warning"] if kind == "hole" else self.color if self.alive else t["text_muted"])
        p.setPen(self.outline(mix(t["bg_base"], color, 0.65), 1.2, self.dashed))
        p.setBrush(mix(t["bg_base"], color, 0.05 if self.dashed else 0.24 if self.hover else 0.16))
        p.drawRoundedRect(QRectF(0, 0, self.w, self.h), 15, 15)
        self.glyph(p, QRectF(11, self.h / 2.0 - 7, 14, 14), color)
        f = font(11, kind in ("layer", "layout") and not self.dashed)
        p.setFont(f)
        p.setPen(QColor(t["text_secondary"] if self.dashed else t["text_primary"]))
        width = self.w - 44
        lines = wrap(self.name, f, width, 2)
        for i, line in enumerate(lines):
            p.drawText(QRectF(32, self.h / 2.0 - 7 * len(lines) + 14 * i, width, 14), _LEFT, line)
        self.port(p)

    def glyph(self, p, r, color):
        """Punto, línea, polígono, cuadrícula o tabla, como en el panel de capas."""
        kind = self.node.get("kind") if self.node["type"] == "layer" else self.node["type"]
        if kind in ("layout", "file", "hole", "more", "", None):
            name = {"layout": "page_icon", "file": "folder_icon", "hole": "plus_icon"}.get(kind, "layers_icon")
            getattr(icons, name)(color.name(), 14).paint(p, r.toRect())
            return
        p.setPen(QPen(color, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        soft = QColor(color)
        soft.setAlpha(90)
        x, y, s = r.x(), r.y(), r.width()
        if kind == "point":
            p.setBrush(color)
            p.setPen(_NO_PEN)
            for a, b in ((.25, .3), (.75, .22), (.5, .75)):
                p.drawEllipse(QPointF(x + a * s, y + b * s), 2.1, 2.1)
        elif kind == "line":
            p.setBrush(_NO_BRUSH)
            p.drawPolyline(QPolygonF([QPointF(x + a * s, y + b * s) for a, b in ((.05, .85), (.35, .35), (.65, .65), (.95, .15))]))
        elif kind == "polygon":
            p.setBrush(soft)
            p.drawPolygon(QPolygonF([QPointF(x + a * s, y + b * s) for a, b in ((.1, .3), (.6, .08), (.95, .5), (.7, .92), (.2, .85))]))
        else:
            p.setBrush(soft if kind == "raster" else _NO_BRUSH)
            p.drawRect(QRectF(x + 1, y + 1.5, s - 2, s - 3))
            p.drawLine(QPointF(x + 1, y + s / 2), QPointF(x + s - 1, y + s / 2))
            p.drawLine(QPointF(x + (s / 2 if kind == "raster" else s / 3), y + 1.5), QPointF(x + (s / 2 if kind == "raster" else s / 3), y + s - 1.5))


def curve(a, b):
    """Rama de mapa mental: sale y llega en horizontal."""
    path = QPainterPath(a)
    bend = max(28.0, abs(b.x() - a.x()) * 0.5)
    path.cubicTo(QPointF(a.x() + bend, a.y()), QPointF(b.x() - bend, b.y()), b)
    return path


class EdgeItem(QGraphicsItem):
    """Conexión entre dos cosas. Las que llevan un dato (`path`) se pueden elegir y quitar con Supr."""

    def __init__(self, a, b, path, color, t, dashed=False):
        super().__init__()
        self.a, self.b, self.path, self.color, self.t, self.dashed = a, b, path, QColor(color), t, dashed
        self.line, self.hover = QPainterPath(), False
        self.setZValue(1)
        if path is not None:
            self.setFlag(_FLAG.ItemIsSelectable)
            self.setAcceptHoverEvents(True)
            self.setToolTip(tr("Conexión. Pulsa Supr para quitarla."))
        a.edges.append(self)
        b.edges.append(self)
        self.follow()

    def follow(self):
        self.prepareGeometryChange()
        self.line = curve(self.a.right(), self.b.left())

    def boundingRect(self):  # noqa: N802
        return self.line.boundingRect().adjusted(-6, -6, 6, 6)

    def shape(self):
        s = QPainterPathStroker()
        s.setWidth(11)
        return s.createStroke(self.line)

    def hoverEnterEvent(self, _e):  # noqa: N802
        self.hover = True
        self.update()

    def hoverLeaveEvent(self, _e):  # noqa: N802
        self.hover = False
        self.update()

    def paint(self, p, _option, _widget=None):
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = QColor(self.t["accent"]) if self.isSelected() else mix(self.t["bg_base"], self.color, 0.95 if self.hover else 0.7)
        pen = QPen(color, 2.6 if self.isSelected() or self.hover else 2.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        if self.dashed:
            pen.setStyle(Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(_NO_BRUSH)
        p.drawPath(self.line)
        tip = self.b.left()                                 # punta: hacia dónde va el dato
        p.setPen(_NO_PEN)
        p.setBrush(color)
        p.drawPolygon(QPolygonF([tip, tip + QPointF(-8, -4.5), tip + QPointF(-8, 4.5)]))


class BandItem(QGraphicsItem):
    """Marco suave con lo que se pidió, alrededor de los pasos de esa petición."""

    def __init__(self, band, t, color):
        super().__init__()
        self.r, self.title, self.t, self.color = QRectF(band["x"], band["y"], band["w"], band["h"]), band["title"], t, color
        self.setZValue(0)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def boundingRect(self):  # noqa: N802
        return self.r.adjusted(-2, -2, 2, 2)

    def paint(self, p, _option, _widget=None):
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(QPen(mix(self.t["bg_base"], self.color, 0.22), 1))
        p.setBrush(mix(self.t["bg_base"], self.color, 0.045))
        p.drawRoundedRect(self.r, 14, 14)
        p.setPen(_NO_PEN)
        p.setBrush(QColor(self.color))
        p.drawEllipse(QPointF(self.r.x() + 18, self.r.y() + 15), 3.5, 3.5)
        f = font(12, True)
        p.setFont(f)
        p.setPen(QColor(self.color))
        width = self.r.width() - 42
        p.drawText(QRectF(self.r.x() + 28, self.r.y() + 6, width, 18), _LEFT, QFontMetricsF(f).elidedText(self.title or tr("Tus pasos"), _ELIDE, width))
