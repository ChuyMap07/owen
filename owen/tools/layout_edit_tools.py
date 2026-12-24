"""Cambios a un layout que ya existe (2.49.0): letra, color, tamaño, fondo, marco, giro, lugar, leyenda, hoja y textos.

Cuatro herramientas generales en vez de una por botón:

- edit_layout_item: aspecto y lugar de cualquier elemento («el título más grande y en rojo», «la leyenda dentro del mapa»).
- edit_layout_legend: contenido de la leyenda (quitar capas, cambiar nombres, dejar sólo lo que se ve).
- edit_layout_page: hoja (fondo, orientación, otra página), estilo del mapa y lugar resaltado.
- set_layout_text: título, subtítulo, fuente, autor, fecha o nota; si ya existe lo cambia y si no lo pone en su lugar.

Deshacer guarda el elemento completo antes del cambio (XML) y lo restaura tal cual.
"""

import json

from qgis.core import (
    QgsLayoutItemLabel,
    QgsLayoutItemLegend,
    QgsLayoutItemMap,
    QgsLayoutItemPage,
    QgsLayoutItemScaleBar,
    QgsLayoutMeasurement,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsReadWriteContext,
)
from qgis.PyQt.QtGui import QColor, QFont, QFontDatabase

from ..core.paper import parse_anchor, parse_orientation, parse_paper
from ..core.text import normalize, parse_color, rank_candidates
from .layout_tools import _fit_legend, _item_kind, _items, _mm, _page_size_mm, layout_names, resolve_item, resolve_layout
from .registry import RISK_EDIT, Param, ToolError

DESIGN = "owen_design"          # opciones con que Owen armó el mapa (para rehacerlo vertical, oscuro…)


# ---------------------------------------------------------------------------------------------- copias para deshacer
def snapshot(items):
    """Función que devuelve los elementos a como estaban."""
    from qgis.PyQt.QtXml import QDomDocument
    saved = []
    for item in items:
        doc = QDomDocument("owen")
        parent = doc.createElement("Items")
        doc.appendChild(parent)
        item.writeXml(parent, doc, QgsReadWriteContext())
        saved.append((item, doc))

    def restore():
        for item, doc in saved:
            node = doc.documentElement().firstChildElement()
            item.readXml(node, doc, QgsReadWriteContext())
            item.finalizeRestoreFromXml()
            item.refresh()
    return restore


def remove_items(lay, items):
    """Quita elementos y devuelve la función que los regresa a su lugar."""
    from qgis.PyQt.QtXml import QDomDocument
    doc = QDomDocument("owen")
    parent = doc.createElement("Items")
    doc.appendChild(parent)
    for item in items:
        item.writeXml(parent, doc, QgsReadWriteContext())
    for item in items:
        lay.removeLayoutItem(item)
    lay.refresh()
    return lambda: (lay.addItemsFromXml(doc.documentElement(), doc, QgsReadWriteContext()), lay.refresh())


# ---------------------------------------------------------------------------------------------- qué elemento
def text_items(lay):
    return [i for i in _items(lay) if isinstance(i, (QgsLayoutItemLabel, QgsLayoutItemLegend, QgsLayoutItemScaleBar))]


def pick(lay, ref):
    """Elementos que nombra `ref`: «título», «leyenda», «todos los textos»."""
    n = normalize(ref or "")
    if n in ("textos", "todo", "todos", "letras", "all", "todos los textos"):
        found = text_items(lay)
        if not found:
            raise ToolError("El layout '%s' no tiene textos." % lay.name())
        return found
    return [resolve_item(lay, ref)]


# ---------------------------------------------------------------------------------------------- letra
def font_families():
    try:
        return list(QFontDatabase.families())
    except TypeError:
        return list(QFontDatabase().families())


def find_font(name):
    """Nombre exacto de la letra instalada; avisa cuáles se parecen si no está."""
    have = font_families()
    n = normalize(name)
    for f in have:
        if normalize(f) == n:
            return f
    same = {"times": "times new roman", "courier": "courier new", "comic": "comic sans ms"}.get(n)
    if same:
        for f in have:
            if normalize(f) == same:
                return f
    near = [f for f in have if normalize(f).startswith(n)] or [r[0] for r in rank_candidates(name, have, threshold=0.75,
                                                                                               limit=3)]
    if len(near) == 1:
        return near[0]
    common = [f for f in ("Barlow", "Spectral", "Arial", "Georgia", "Calibri", "Verdana") if f in have]
    raise ToolError("No tienes instalada la letra «%s». Prueba con: %s." % (name, ", ".join((near[:3] or common)[:5])))


def change_format(fmt, family=None, size=None, percent=None, bold=None, italic=None, color=None):
    from qgis.core import QgsTextFormat
    from .map_design_tools import _style_string, _weight
    f = QgsTextFormat(fmt)
    font = QFont(f.font())
    if family:
        font.setFamily(family)
        try:
            f.setFamilies([family])
        except AttributeError:              # QGIS < 3.30
            pass
    if bold is not None:
        font.setBold(bool(bold))
        font.setWeight(_weight("Bold" if bold else "Normal"))
    if italic is not None:
        font.setItalic(bool(italic))
    now = float(size) if size else f.size() * float(percent) / 100.0 if percent else f.size()
    now = min(max(now, 3.0), 200.0)
    f.setFont(font)
    if family or bold is not None or italic is not None:
        f.setNamedStyle(_style_string(font))
    f.setSize(now)
    if color:
        f.setColor(QColor(color))
    return f


def _legend_formats(legend, change):
    from .normed_layout_tools import legend_components
    for comp in legend_components():
        style = legend.rstyle(comp)
        try:
            style.setTextFormat(change(style.textFormat()))
        except AttributeError:              # QGIS < 3.30
            from qgis.core import QgsTextFormat
            new = change(QgsTextFormat.fromQFont(style.font()))
            font = QFont(new.font())
            font.setPointSizeF(new.size())
            style.setFont(font)
        try:
            legend.setStyle(comp, style)
        except TypeError:
            pass


def _grow_label(lay, label, before):
    """El cuadro del texto crece con la letra; lo que estaba justo debajo (el subtítulo) baja lo mismo."""
    need = label.sizeForText()
    size, pos = label.sizeWithUnits(), label.positionWithUnits()
    pw, _ph = _page_size_mm(lay.pageCollection().pages()[0])
    need_w = need.width() + 0.5
    w = size.width()
    if need_w > w:
        w = min(need_w, pw - pos.x() - 5.0) if need_w <= pw else pw - pos.x() - 5.0
    lines = max(1, int(-(-need_w // max(w, 1.0))))
    h = max(before[1] if lines == 1 and need.height() <= before[1] else 0.0, need.height() * lines)
    grown = h - size.height()
    label.attemptResize(QgsLayoutSize(w, h, _mm()))
    if grown <= 0.1:
        return
    for other in _items(lay):
        if other is label or not isinstance(other, QgsLayoutItemLabel):
            continue
        p = other.positionWithUnits()
        if pos.y() + size.height() - 2.5 <= p.y() < pos.y() + h and p.x() < pos.x() + w and \
                p.x() + other.sizeWithUnits().width() > pos.x():
            other.attemptMove(QgsLayoutPoint(p.x(), p.y() + grown, _mm()))


# ---------------------------------------------------------------------------------------------- lugar
def _rect(item):
    p, s = item.pagePositionWithUnits(), item.sizeWithUnits()
    return p.x(), p.y(), s.width(), s.height()


def _move(item, x, y):
    page = max(0, item.page())
    item.attemptMove(QgsLayoutPoint(float(x), float(y), _mm()), True, False, page)


def _inside(box, size, anchor, margin=4.0):
    from ..core.paper import ANCHORS
    fx, fy = ANCHORS.get(anchor or "abajo-izquierda", (0.0, 1.0))
    return (box[0] + margin + fx * max(0.0, box[2] - 2 * margin - size[0]),
            box[1] + margin + fy * max(0.0, box[3] - 2 * margin - size[1]))


def _beside(box, size, side, gap=3.0):
    side = normalize(side or "abajo")
    if side.startswith(("arrib", "encim", "above", "top")):
        return box[0], box[1] - gap - size[1]
    if side.startswith(("izq", "left")):
        return box[0] - gap - size[0], box[1]
    if side.startswith(("der", "right", "lado")):
        return box[0] + box[2] + gap, box[1]
    return box[0], box[1] + box[3] + gap


UNITS = {   # texto → (nombre en QGIS, etiqueta, metros)
    "km": ("Kilometers", " km", 1000.0), "m": ("Meters", " m", 1.0), "mi": ("Miles", " mi", 1609.344),
    "ft": ("Feet", " ft", 0.3048), "nmi": ("NauticalMiles", " nmi", 1852.0),
}


def parse_unit(text):
    n = normalize(text or "")
    if n in UNITS:
        return n
    for key, words in (("nmi", ("nautic", "marin")), ("km", ("kilom",)), ("mi", ("mill", "mile")), ("ft", ("pie", "feet", "foot")),
                       ("m", ("metro", "meter", "metre"))):
        if any(w in n for w in words):
            return key
    return None


def _nice(value):
    import math
    if not value > 0:
        return 1.0
    mag = 10 ** math.floor(math.log10(value))
    return max(s * mag for s in (1, 2, 2.5, 5) if s * mag <= value * 1.0001)


def _bar_units(bar, unit=None, segments=None):
    """Cambia unidades o segmentos sin que la barra cambie mucho de largo; los números quedan redondos."""
    label = (bar.unitLabel() or "").strip()
    now = {"km": 1000.0, "m": 1.0, "mi": 1609.344, "ft": 0.3048, "nmi": 1852.0}.get(label, 1000.0)
    total = bar.unitsPerSegment() * now * max(1, bar.numberOfSegments())
    if unit:
        name, text, now = UNITS[unit]
        try:
            from qgis.core import Qgis
            bar.setUnits(getattr(Qgis.DistanceUnit, name))
        except (ImportError, AttributeError):
            from qgis.core import QgsUnitTypes
            bar.setUnits(getattr(QgsUnitTypes, "Distance" + name))
        bar.setUnitLabel(text)
    if segments:
        bar.setNumberOfSegments(int(segments))
    bar.setUnitsPerSegment(_nice(total / now / max(1, bar.numberOfSegments())))
    bar.update()


def _next_north(item, symbol):
    """Cambia la flecha de norte por otra de las que trae QGIS."""
    import os
    import re
    from qgis.core import QgsApplication
    if not hasattr(item, "setPicturePath") or _item_kind(item) not in ("north", "picture"):
        raise ToolError("Eso no es una flecha de norte.")
    found = {}
    for folder in QgsApplication.svgPaths():
        for i in range(1, 12):
            path = os.path.join(folder, "arrows", "NorthArrow_%02d.svg" % i)
            if i not in found and os.path.exists(path):
                found[i] = path
    if not found:
        raise ToolError("No encontré las flechas de norte de QGIS.")
    m = re.search(r"\d+", str(symbol))
    if m and int(m.group(0)) not in found:
        raise ToolError("Hay flechas del %d al %d." % (min(found), max(found)))
    now = re.search(r"NorthArrow_(\d+)", item.picturePath() or "")
    keys = sorted(found)
    key = int(m.group(0)) if m else keys[(keys.index(int(now.group(1))) + 1) % len(keys)] if now and int(
        now.group(1)) in found else 4 if 4 in found else keys[0]
    item.setPicturePath(found[key])


def _hex(value, what="color"):
    c = parse_color(value)
    if not c:
        raise ToolError("No reconozco el color «%s»." % value)
    return c


# ---------------------------------------------------------------------------------------------- textos con papel propio
def find_role(lay, role):
    """Texto del layout que hace de título, subtítulo, fuente o créditos (por su nombre o por lo que dice)."""
    from ..core import map_review as R
    names = {"titulo": ("titulo", "title"), "subtitulo": ("subtitulo", "subtitle"), "fuente": ("fuente", "source"),
             "creditos": ("creditos", "autor", "credits")}[role]
    texts = [i for i in _items(lay) if isinstance(i, QgsLayoutItemLabel)]
    for i in texts:
        if normalize(i.id()) in names:
            return i
    if role == "fuente":
        return next((i for i in texts if R.is_source_text(i.text())), None)
    if role == "titulo":
        rest = [i for i in texts if not i.id() and not R.is_source_text(i.text()) and "[%" not in i.text() and
                not R.has_scale_text(i.text())]
        return max(rest, key=lambda i: i.textFormat().size()) if rest else None
    return None


def register(qtools):
    reg = qtools.registry
    lay_param = Param("layout", "string", "nombre del layout (opcional si sólo hay uno)", required=False)

    @reg.tool("edit_layout_item",
              "Cambia el aspecto o el lugar de un elemento de un layout que ya existe: letra (font, size_pt, "
              "size_percent, bold, italic, color, align), fondo y marco, giro, transparencia, bloquear, ocultar, moverlo "
              "unos mm, dentro de otro, junto a otro o alineado; columnas de la leyenda; unidades y segmentos de la "
              "barra de escala. item: titulo, subtitulo, fuente, leyenda, escala, norte, mapa, ubicacion, logo, o "
              "'textos' para toda la letra.",
              [Param("item", "string", "elemento, o 'textos' para todos"), lay_param,
               Param("font", "string", "tipo de letra, p. ej. Georgia", required=False),
               Param("size_pt", "number", "tamaño de letra en puntos", required=False),
               Param("size_percent", "number", "tamaño relativo: 125 = más grande, 80 = más chico", required=False),
               Param("bold", "boolean", "negritas", required=False),
               Param("italic", "boolean", "cursivas", required=False),
               Param("color", "string", "color de la letra o del dibujo", required=False),
               Param("align", "string", "izquierda | centro | derecha (texto)", required=False),
               Param("background", "string", "color de fondo, o 'no' para quitarlo", required=False),
               Param("frame", "string", "color del marco, 'si' o 'no'", required=False),
               Param("frame_width_mm", "number", "grosor del marco", required=False),
               Param("opacity", "number", "0 a 1", required=False),
               Param("rotation", "number", "grados (en el mapa gira su contenido)", required=False),
               Param("position", "string", "arriba-izquierda, abajo-derecha, centro…", required=False),
               Param("move_x_mm", "number", "mover a la derecha (negativo: izquierda)", required=False),
               Param("move_y_mm", "number", "mover hacia abajo (negativo: arriba)", required=False),
               Param("inside", "string", "ponerlo dentro de este elemento (con position)", required=False),
               Param("next_to", "string", "ponerlo junto a este elemento", required=False),
               Param("side", "string", "abajo | arriba | izquierda | derecha de next_to", required=False),
               Param("align_with", "string", "alinearlo con este elemento", required=False),
               Param("edge", "string", "borde que se alinea: izquierda, derecha, arriba, abajo, centro", required=False),
               Param("columns", "integer", "columnas de la leyenda", required=False),
               Param("units", "string", "km | m | mi | ft | nmi (barra de escala)", required=False),
               Param("segments", "integer", "segmentos de la barra de escala", required=False),
               Param("zoom_percent", "number", "acercar el mapa: 125 = más cerca, 80 = más lejos", required=False),
               Param("symbol", "string", "flecha de norte: 'otro' para la siguiente, o un número del 1 al 11", required=False),
               Param("visible", "boolean", "mostrar u ocultar", required=False),
               Param("locked", "boolean", "bloquear para no moverlo sin querer", required=False)],
              risk=RISK_EDIT, aliases={"element": "item", "elemento": "item", "font_size": "size_pt", "size": "size_pt",
                                       "scale_percent": "size_percent", "fill_color": "background", "fondo": "background",
                                       "marco": "frame", "letra": "font", "columnas": "columns", "lock": "locked"})
    def edit_layout_item(item, layout=None, font=None, size_pt=None, size_percent=None, bold=None, italic=None, color=None,
                         align=None, background=None, frame=None, frame_width_mm=None, opacity=None, rotation=None,
                         position=None, move_x_mm=None, move_y_mm=None, inside=None, next_to=None, side=None,
                         align_with=None, edge=None, columns=None, units=None, segments=None, zoom_percent=None,
                         symbol=None, visible=None, locked=None):
        lay = resolve_layout(layout)
        items = pick(lay, item)
        family = find_font(font) if font else None
        tint = _hex(color) if color else None
        unit = parse_unit(units) if units else None
        if units and not unit:
            raise ToolError("No conozco la unidad «%s»: usa km, m, millas, pies o millas náuticas." % units)
        if columns and not isinstance(items[0], QgsLayoutItemLegend):
            raise ToolError("Las columnas son de la leyenda.")
        if (unit or segments) and not isinstance(items[0], QgsLayoutItemScaleBar):
            raise ToolError("Las unidades y los segmentos son de la barra de escala.")
        percent = float(size_percent) if size_percent else None
        if percent and not 10 <= percent <= 600:
            raise ToolError("Ese tamaño es demasiado: usa entre 10 y 600 %.")
        other = resolve_item(lay, inside or next_to or align_with) if (inside or next_to or align_with) else None
        if other is not None and other in items:
            raise ToolError("No puedo alinear un elemento con él mismo.")
        # el subtítulo puede moverse al crecer el título: también se guarda
        keep = list(items) + ([i for i in _items(lay) if isinstance(i, QgsLayoutItemLabel) and i not in items]
                              if percent or size_pt else [])
        undo = snapshot(keep)
        done = []

        def note(text):
            if text not in done:
                done.append(text)
        for it in items:
            letter = family or size_pt or percent or bold is not None or italic is not None or tint
            box = _rect(it)
            center = (box[0] + box[2] / 2.0, box[1] + box[3] / 2.0)
            resized = False
            if letter and isinstance(it, (QgsLayoutItemLabel, QgsLayoutItemLegend, QgsLayoutItemScaleBar)):
                def change(f):
                    return change_format(f, family, size_pt, percent, bold, italic, tint)
                if isinstance(it, QgsLayoutItemLabel):
                    it.setTextFormat(change(it.textFormat()))
                    _grow_label(lay, it, (box[2], box[3]))
                elif isinstance(it, QgsLayoutItemLegend):
                    old = it.symbolHeight(), it.symbolWidth()
                    _legend_formats(it, change)
                    if percent:
                        it.setSymbolHeight(old[0] * percent / 100.0)
                        it.setSymbolWidth(old[1] * percent / 100.0)
                    it.setResizeToContents(True)
                    _fit_legend(lay, it)
                    resized = True
                else:
                    it.setTextFormat(change(it.textFormat()))
                    if percent:
                        it.setHeight(it.height() * percent / 100.0)
                        total = it.unitsPerSegment() * percent / 100.0
                        it.setUnitsPerSegment(_nice(total) if percent > 100 else _nice(total))
                    it.update()
                    resized = True
                note("letra" if family else "tamaño" if (size_pt or percent) else "color" if tint else "letra")
                if tint and (family or size_pt or percent):
                    note("color")
            elif percent:
                f = percent / 100.0
                pw, ph = _page_size_mm(lay.pageCollection().pages()[0])
                w, h = box[2] * f, box[3] * f
                if isinstance(it, QgsLayoutItemMap):
                    w, h = min(w, pw - 6.0), min(h, ph - 6.0)
                scale = it.scale() if isinstance(it, QgsLayoutItemMap) else None
                it.attemptResize(QgsLayoutSize(w, h, _mm()))
                x = min(max(center[0] - w / 2.0, 3.0), max(pw - w - 3.0, 3.0))
                y = min(max(center[1] - h / 2.0, 3.0), max(ph - h - 3.0, 3.0))
                _move(it, x, y)
                if scale:
                    it.setScale(scale)
                note("tamaño")
            if tint and not isinstance(it, (QgsLayoutItemLabel, QgsLayoutItemLegend, QgsLayoutItemScaleBar)):
                if hasattr(it, "setSvgFillColor"):
                    it.setSvgFillColor(QColor(tint))
                    it.setSvgStrokeColor(QColor(tint).lighter(170))
                elif hasattr(it, "setSymbol"):
                    sym = it.symbol().clone()
                    sym.setColor(QColor(tint))
                    it.setSymbol(sym)
                else:
                    raise ToolError("A ese elemento no se le puede cambiar el color; sí su marco o su fondo.")
                note("color")
            if symbol:
                _next_north(it, symbol)
                note("símbolo")
            if columns:
                it.setColumnCount(max(1, min(int(columns), 8)))
                it.setSplitLayer(int(columns) > 1)
                it.setResizeToContents(True)
                _fit_legend(lay, it)
                resized = True
                note("columnas")
            if unit or segments:
                _bar_units(it, unit, segments)
                resized = True
                note("unidades" if unit else "segmentos")
            if align:
                if not isinstance(it, QgsLayoutItemLabel):
                    raise ToolError("Sólo los textos se alinean a la izquierda, al centro o a la derecha.")
                from .map_design_tools import _align
                a = normalize(align)
                side_name = "AlignHCenter" if a.startswith(("cent", "med")) else "AlignRight" if a.startswith(
                    ("der", "right")) else "AlignLeft"
                if len(items) == 1 and side_name == "AlignHCenter":
                    # un título centrado se centra en la hoja, no en su cuadro
                    pw, _ph = _page_size_mm(lay.pageCollection().pages()[0])
                    left = min(box[0], pw - box[0] - box[2]) if box[0] + box[2] < pw else 10.0
                    left = max(min(left, 20.0), 0.0)
                    it.attemptResize(QgsLayoutSize(pw - 2 * left, _rect(it)[3], _mm()))
                    _move(it, left, _rect(it)[1])
                it.setHAlign(_align(side_name))
                note("alineación")
            if background is not None:
                off = normalize(str(background)) in ("no", "false", "ninguno", "sin", "transparente", "none", "")
                it.setBackgroundEnabled(not off)
                if not off:
                    it.setBackgroundColor(QColor(_hex("blanco" if normalize(str(background)) in ("si", "true") else
                                                      background)))
                note("fondo")
            if frame is not None or frame_width_mm:
                n = normalize(str(frame if frame is not None else "si"))
                off = n in ("no", "false", "ninguno", "sin", "none")
                it.setFrameEnabled(not off)
                if not off:
                    if n not in ("si", "true", "yes"):
                        it.setFrameStrokeColor(QColor(_hex(frame)))
                    it.setFrameStrokeWidth(QgsLayoutMeasurement(float(frame_width_mm or 0.3), _mm()))
                elif isinstance(it, QgsLayoutItemMap):      # el estilo atlas lleva además un marco por fuera
                    for shape in _items(lay):
                        if normalize(shape.id()) == "marco":
                            keep_undo = remove_items(lay, [shape])
                            before = undo

                            def undo(a=before, b=keep_undo):
                                a()
                                b()
                note("marco")
            if opacity is not None:
                it.setItemOpacity(min(max(float(opacity), 0.05), 1.0))
                note("transparencia")
            if rotation is not None:
                if isinstance(it, QgsLayoutItemMap):
                    it.setMapRotation(float(rotation))
                else:
                    it.setItemRotation(float(rotation))
                note("giro")
            if zoom_percent:
                if not isinstance(it, QgsLayoutItemMap):
                    raise ToolError("Sólo el mapa se acerca o se aleja.")
                it.setScale(it.scale() * 100.0 / float(zoom_percent))
                note("escala")
            # ---- lugar
            size = _rect(it)[2:]
            if inside:
                _move(it, *_inside(_rect(other), size, parse_anchor(position) if position else None))
                if isinstance(it, QgsLayoutItemLegend) and background is None and not it.hasBackground():
                    it.setBackgroundEnabled(True)
                    it.setBackgroundColor(_paper_color(lay))
                    it.setBoxSpace(max(it.boxSpace(), 2.0))
                    _fit_legend(lay, it)
                    _move(it, *_inside(_rect(other), _rect(it)[2:], parse_anchor(position) if position else None))
                if it.zValue() < other.zValue():
                    lay.moveItemToTop(it)
                note("lugar")
            elif next_to:
                _move(it, *_beside(_rect(other), size, side))
                note("lugar")
            elif align_with:
                b, e = _rect(other), normalize(edge or "izquierda")
                now = _rect(it)
                x, y = now[0], now[1]
                if e.startswith("der"):
                    x = b[0] + b[2] - now[2]
                elif e.startswith("arr"):
                    y = b[1]
                elif e.startswith("ab"):
                    y = b[1] + b[3] - now[3]
                elif e.startswith("cen"):
                    x = b[0] + (b[2] - now[2]) / 2.0
                else:
                    x = b[0]
                _move(it, x, y)
                note("lugar")
            elif position:
                anchor = parse_anchor(position)
                if not anchor:
                    raise ToolError("No entendí el lugar «%s»: di por ejemplo abajo a la derecha." % position)
                pw, ph = _page_size_mm(lay.pageCollection().pages()[0])
                _move(it, *_inside((0.0, 0.0, pw, ph), size, anchor, 10.0))
                note("lugar")
            elif resized:                   # que no se salga de la hoja al crecer
                pw, ph = _page_size_mm(lay.pageCollection().pages()[0])
                x, y, w, h = _rect(it)
                _move(it, max(2.0, min(x, pw - w - 4.0)), max(2.0, min(y, ph - h - 4.0)))
            if move_x_mm or move_y_mm:
                x, y = _rect(it)[:2]
                _move(it, x + float(move_x_mm or 0), y + float(move_y_mm or 0))
                note("lugar")
            if visible is not None:
                it.setVisibility(bool(visible))
                note("visible" if visible else "oculto")
            if locked is not None:
                it.setLocked(bool(locked))
                note("bloqueado" if locked else "desbloqueado")
            it.refresh()
        if not done:
            raise ToolError("Dime qué cambio: tamaño, letra, color, fondo, marco, lugar…")
        lay.refresh()
        from ..core.i18n import tr
        from .normed_layout_tools import _lang
        done = [tr(d, _lang()) for d in done]       # el resto del mensaje lo traduce el chat
        label = "textos" if len(items) > 1 else items[0].id() or _item_kind(items[0])
        qtools._push_undo("cambio en '%s'" % label, lambda: (undo(), lay.refresh()))
        out = {"message": "Listo, cambié '%s' en el layout '%s': %s." % (label, lay.name(), ", ".join(done)),
               "layout": lay.name(), "changed": done}
        if zoom_percent or (rotation is not None and isinstance(items[0], QgsLayoutItemMap)):
            out["scale"] = round(items[0].scale())
        covered = _covering(lay, items[0]) if len(items) == 1 else None
        if covered:
            out["message"] += " Ojo: quedó encima de '%s'." % covered
        return out

    @reg.tool("edit_layout_legend",
              "Cambia el contenido de la leyenda de un layout: quitar capas, dejar sólo algunas, cambiar el nombre con "
              "que aparecen, su título, o mostrar sólo lo que se ve en el mapa. No cambia las capas del proyecto.",
              [lay_param, Param("title", "string", "título de la leyenda (vacío = sin título)", required=False),
               Param("remove", "array", "capas o clases que se quitan", required=False),
               Param("keep", "array", "dejar sólo estas capas", required=False),
               Param("rename", "object", "{nombre actual: nombre nuevo} de capas o clases", required=False),
               Param("only_visible", "boolean", "sólo lo que se ve en el mapa", required=False)],
              risk=RISK_EDIT, aliases={"titulo": "title", "quitar": "remove", "renombrar": "rename", "layers": "keep"})
    def edit_layout_legend(layout=None, title=None, remove=None, keep=None, rename=None, only_visible=None):
        from qgis.core import QgsMapLayerLegendUtils
        lay = resolve_layout(layout)
        legend = resolve_item(lay, None, "legend")
        undo = snapshot([legend])
        done = []
        if title is not None:
            legend.setTitle(title)
            done.append("título")
        if remove or keep or rename:
            legend.setAutoUpdateModel(False)
        root = legend.model().rootGroup()

        def shown(node):
            return (node.customProperty("legend/title-label") or node.name() or "").replace("\n", " ")

        def match(ref):
            """(nodo, índice de clase o None) que se llama así en la leyenda."""
            n = normalize(ref)
            nodes = root.findLayers()
            for node in nodes:
                if n in (normalize(shown(node)), normalize(node.name())):
                    return node, None
            for node in nodes:
                for i, x in enumerate(legend.model().layerLegendNodes(node)):
                    if normalize(str(_label(x))) == n:
                        return node, i
            ranked = rank_candidates(ref, [shown(x) for x in nodes], threshold=0.6, limit=1)
            if ranked:
                return next(x for x in nodes if shown(x) == ranked[0][0]), None
            raise ToolError("En la leyenda no hay «%s». Tiene: %s." % (ref, ", ".join(shown(x) for x in nodes) or "nada"))

        def order(node, drop=None):
            now = QgsMapLayerLegendUtils.legendNodeOrder(node) if QgsMapLayerLegendUtils.hasLegendNodeOrder(node) else \
                list(range(len(legend.model().layerLegendNodes(node))))
            return [v for i, v in enumerate(now) if i != drop]
        for ref in _list(remove):
            node, i = match(ref)
            if i is None:
                node.parent().removeChildNode(node)
            else:
                QgsMapLayerLegendUtils.setLegendNodeOrder(node, order(node, i))
                legend.model().refreshLayerLegend(node)
            done.append("sin «%s»" % ref)
        if keep:
            wanted = [match(ref)[0] for ref in _list(keep)]
            for node in list(root.findLayers()):
                if node not in wanted:
                    node.parent().removeChildNode(node)
            done.append("sólo %s" % ", ".join(_list(keep)))
        for old, new in (rename or {}).items():
            node, i = match(old)
            if i is None:
                node.setCustomProperty("legend/title-label", new)
                if len(legend.model().layerLegendNodes(node)) == 1 and _alone(legend.model().layerLegendNodes(node)[0]):
                    QgsMapLayerLegendUtils.setLegendNodeUserLabel(node, 0, new)
            else:
                QgsMapLayerLegendUtils.setLegendNodeUserLabel(node, order(node)[i], new)
            legend.model().refreshLayerLegend(node)
            done.append("«%s» ahora dice «%s»" % (old, new))
        if only_visible is not None:
            legend.setLegendFilterByMapEnabled(bool(only_visible))
            done.append("sólo lo que se ve en el mapa" if only_visible else "todas las clases")
        if not done:
            raise ToolError("Dime qué cambio en la leyenda: título, quitar una capa o cambiarle el nombre.")
        legend.setResizeToContents(True)
        _fit_legend(lay, legend)
        legend.refresh()
        lay.refresh()
        qtools._push_undo("leyenda de '%s'" % lay.name(), lambda: (undo(), lay.refresh()))
        return {"message": "Leyenda de '%s': %s." % (lay.name(), "; ".join(done)), "layout": lay.name()}

    @reg.tool("edit_layout_page",
              "Cambia la hoja o el estilo completo de un layout que ya existe: color de fondo (background), "
              "orientation (reacomoda los elementos), agregar una página, style (claro, oscuro, atlas, pastel, brillo, "
              "recorte, suizo, academico, dramatico, cartel, iluminado, marino, plumilla, fantasia, crestas, acuarela, boceto, bloques, "
              "tipografico), palette (colores de Sanzo Wada), focus para resaltar un lugar y apagar lo demás (focus_effect dice cómo), "
              "symbols (simbología especial de una capa), texture (papel), view (globo o polos), oblique, timeline o size_by.",
              [lay_param, Param("background", "string", "color de la hoja", required=False),
               Param("orientation", "string", "vertical | horizontal", required=False),
               Param("size", "string", "hoja o formato de pantalla", required=False),
               Param("style", "string", "estilo del mapa", required=False),
               Param("focus", "string", "lugar que se resalta; 'no' para quitarlo", required=False),
               Param("palette", "string", "colores de Sanzo Wada: número (1 a 348) o cómo son («azules suaves»); 'no' para "
                                          "quitarlos", required=False),
               Param("focus_effect", "string", "cómo se ve el lugar resaltado: resaltar | elevado | hundido | banda | despegado | desenfoque | gris", required=False),
               Param("symbols", "string", "simbología especial de una capa: «cruz:Municipios», «madera»…; 'no' para quitarla", required=False),
               Param("texture", "string", "papel | doblado | arrugado | gastado | vineta | no", required=False),
               Param("view", "string", "polo sur | polo norte | globo | mundo | no", required=False),
               Param("oblique", "boolean", "relieve en vista oblicua", required=False),
               Param("timeline", "string", "campo de fecha para las barras por año, sí o no", required=False),
               Param("size_by", "string", "campo numérico que da el tamaño de los puntos; 'no' para quitarlo", required=False),
               Param("ranking", "boolean", "lista de los valores más altos", required=False),
               Param("inset", "boolean", "mapa de ubicación", required=False),
               Param("add_page", "boolean", "agregar una página en blanco", required=False)],
              risk=RISK_EDIT, aliases={"color": "background", "fondo": "background", "estilo": "style",
                                       "orientacion": "orientation", "highlight": "focus", "paleta": "palette",
                                       "combinacion": "palette", "colores": "palette"})
    def edit_layout_page(layout=None, background=None, orientation=None, size=None, style=None, focus=None, palette=None,
                         ranking=None, inset=None, add_page=None, focus_effect=None, texture=None, view=None, oblique=None, timeline=None,
                         size_by=None, symbols=None):
        lay = resolve_layout(layout)
        pages = lay.pageCollection()
        messages = []
        orient = parse_orientation(orientation) if orientation else None
        w, h = _page_size_mm(pages.pages()[0])
        if orient and not size and orient == ("horizontal" if w > h else "vertical"):
            messages.append("La hoja ya está en %s." % orient)
            orient = None
        made = lay.customProperty(DESIGN)
        art = {key: v for key, v in (("focus_effect", focus_effect), ("texture", texture), ("view", view), ("oblique", oblique),
                                     ("timeline", timeline), ("size_by", size_by), ("symbols", symbols)) if v is not None}
        if style or focus or palette or art or ranking is not None or inset is not None or (made and (orient or size)):
            opts = {}
            if made:
                try:
                    opts = json.loads(made)
                except ValueError:
                    opts = {}
            for key, value in (("style", style), ("orientation", orient), ("size", size), ("focus", focus),
                               ("palette", palette), ("ranking", ranking), ("inset", inset)):
                if value is not None:
                    opts[key] = value
            opts.update(art)
            if style and "texture" not in art:
                opts.pop("texture", None)       # cada estilo trae su papel
            from ..core import map_style as S
            if S.parse_view(opts.get("view")) and S.STYLES[S.parse_style(opts.get("style"))].get("art") in S.RELIEF:
                opts.pop("view" if style else "style")      # el terreno y el planeta no van juntos: manda lo último que se pidió
            for key in ("focus", "palette", "focus_effect", "view", "timeline", "size_by", "symbols"):
                if normalize(str(opts.get(key) or "")) in ("no", "ninguno", "ninguna", "nada"):
                    opts.pop(key)
            if opts.get("focus_effect") and not opts.get("focus"):
                raise ToolError("¿Qué lugar resalto? Dime por ejemplo: resalta Jalisco con efecto %s." % (S.parse_effect(focus_effect) or "elevado"))
            if size and not orient:
                opts.pop("orientation", None)
            if opts.get("tool"):            # mapas en serie y dashboards: se rehacen con su propia herramienta
                change = {n: v for n, v in (("style", style), ("palette", palette), ("orientation", orient), ("size", size)) if v is not None}
                if not change:
                    raise ToolError("En un atlas o dashboard puedo cambiar el estilo, la paleta, la hoja y la orientación; cada página ya "
                                    "resalta su propio lugar.")
                out = reg.execute(opts["tool"], dict(change, layout=lay.name()))
            else:
                out = reg.execute("design_map", dict(opts, layout=lay.name(), replace=bool(made)))
            messages.append(out["message"])
            lay = resolve_layout(out["layout"])
            pages = lay.pageCollection()
        elif orient or size:
            messages.append(_reflow(qtools, lay, size, orient))
        if background:
            from qgis.core import QgsFillSymbol
            old = pages.pageStyleSymbol().clone()
            pages.setPageStyleSymbol(QgsFillSymbol.createSimple({"color": _hex(background), "outline_style": "no"}))
            lay.refresh()
            qtools._push_undo("fondo de '%s'" % lay.name(), lambda: (pages.setPageStyleSymbol(old), lay.refresh()))
            messages.append("La hoja de '%s' ahora es de color %s." % (lay.name(), background))
        if add_page:
            page = QgsLayoutItemPage(lay)
            page.setPageSize(pages.pages()[0].pageSize())
            pages.addPage(page)
            lay.refresh()
            qtools._push_undo("página nueva en '%s'" % lay.name(), lambda: (pages.deletePage(page), lay.refresh()))
            messages.append("Agregué una página a '%s' (ahora tiene %d)." % (lay.name(), pages.pageCount()))
        if not messages:
            raise ToolError("Dime qué cambio en la hoja: color, orientación, estilo o agregar una página.")
        return {"message": " ".join(messages), "layout": lay.name()}

    @reg.tool("set_layout_text",
              "Pone o cambia un texto de un layout que ya existe según su papel: titulo, subtitulo, fuente (de los datos), "
              "autor, fecha o nota. Si no existe lo agrega en su lugar con la letra del mapa.",
              [Param("role", "string", "titulo | subtitulo | fuente | autor | fecha | nota"),
               Param("text", "string", "texto (la fecha se pone sola si falta)", required=False), lay_param,
               Param("position", "string", "lugar de la nota", required=False)],
              risk=RISK_EDIT, aliases={"texto": "text", "tipo": "role", "kind": "role"})
    def set_layout_text(role, text=None, layout=None, position=None):
        from ..core import norma
        from .map_design_tools import _text, text_format
        from .normed_layout_tools import _lang
        lay = resolve_layout(layout)
        role = normalize(role)
        role = next((r for r in ("subtitulo", "titulo", "fuente", "autor", "fecha", "nota") if r in role), None) or {
            "title": "titulo", "subtitle": "subtitulo", "source": "fuente", "author": "autor", "date": "fecha",
            "note": "nota"}.get(role)
        if not role:
            raise ToolError("Puedo poner título, subtítulo, fuente, autor, fecha o una nota.")
        lang = _lang()
        t = norma.texts(lang)
        text = (text or "").strip()
        if role == "fecha" and not text:
            text = norma.date_text(None, lang)
        if not text:
            raise ToolError("¿Qué texto pongo?")
        if "{" in text and lay.atlas().enabled() and lay.atlas().coverageLayer() is not None:
            from ..core.atlas_series import template      # «Municipio de {nombre}»: cambia con cada página
            from .atlas_series_tools import _name_field
            cover = lay.atlas().coverageLayer()
            text = template(text, [f.name() for f in cover.fields()], _name_field(cover))
        pw, ph = _page_size_mm(lay.pageCollection().pages()[0])
        k = min(max(min(pw, ph) / 215.9, 0.62), 4.0)
        title = find_role(lay, "titulo")
        ink = title.textFormat().color().name() if title is not None else "#1B2A30"
        if role == "fuente":
            text = t["source"] % text.rstrip(".") if not _starts_source(text) else text
        target = find_role(lay, "creditos" if role in ("autor", "fecha") else role) if role != "nota" else None
        if target is not None:
            undo = snapshot([i for i in _items(lay) if isinstance(i, QgsLayoutItemLabel)])
            box = _rect(target)
            if role == "autor":
                parts = [p for p in target.text().split(" · ") if p]
                known = target.customProperty("owen_autor")
                parts = [p for p in parts if p != known]
                text_new = " · ".join([text] + parts)
                target.setCustomProperty("owen_autor", text)
            elif role == "fecha":
                parts = [p for p in target.text().split(" · ") if p and p != norma.date_text(None, lang)]
                text_new = " · ".join(parts + [text])
            else:
                text_new = text
            target.setText(text_new)
            if role in ("titulo", "subtitulo"):
                _grow_label(lay, target, (box[2], box[3]))
            target.refresh()
            lay.refresh()
            qtools._push_undo("texto del layout", lambda: (undo(), lay.refresh()))
            return {"message": "Listo: el layout '%s' ahora dice «%s»." % (lay.name(), text_new), "layout": lay.name()}
        m = 12.0 * k
        moved = None
        if role == "titulo":
            label = _text(lay, text, (m, 7.0 * k, pw - 2 * m, 10.0 * k), text_format(20 * k, ink, "Bold"), "Título")
        elif role == "subtitulo":
            x, y, w = m, 17.0 * k, pw - 2 * m
            if title is not None:
                tx, ty, tw, th = _rect(title)
                need = title.sizeForText().height()
                x, y, w = tx, ty + min(th, need + 0.3 * k), tw
            label = _text(lay, text, (x, y, w, 6.2 * k), text_format(11 * k, "#66757B" if QColor(ink).lightness() < 128
                                                                    else "#A9B4B7"), "Subtítulo")
            if title is not None:
                label.setHAlign(title.hAlign())
                label.attemptResize(QgsLayoutSize(max(w, min(label.sizeForText().width() + 1, pw - x - 5)), 6.2 * k, _mm()))
            moved = _make_room(lay, label)
        elif role == "nota":
            label = _text(lay, text, (m, ph - m - 6 * k, pw / 2.0, 6 * k), text_format(9 * k, ink), "Nota")
            need = label.sizeForText()
            label.attemptResize(QgsLayoutSize(min(need.width() + 1.0, pw - 2 * m), need.height() *
                                              (1 if need.width() + 1 <= pw - 2 * m else 2), _mm()))
            anchor = parse_anchor(position) if position else "abajo-izquierda"
            _move(label, *_inside((0, 0, pw, ph), _rect(label)[2:], anchor or "abajo-izquierda", 10.0))
        else:
            right = role != "fuente"
            y = ph - 7.5 * k
            label = _text(lay, text, (pw / 2.0 if right else m, y, pw / 2.0 - m, 4.5 * k), text_format(7 * k, "#66757B"),
                          "Créditos" if right else "Fuente", right=right)
            if role == "autor":
                label.setCustomProperty("owen_autor", text)
        lay.moveItemToTop(label)
        lay.refresh()
        qtools._push_undo("texto en '%s'" % lay.name(),
                          lambda: (lay.removeLayoutItem(label), moved() if moved else None, lay.refresh()))
        return {"message": "Agregué al layout '%s': «%s»." % (lay.name(), text), "layout": lay.name()}

    return reg


def _starts_source(text):
    return normalize(text).startswith(("fuente", "source", "fonte"))


def _label(node):
    from qgis.PyQt.QtCore import Qt
    role = getattr(Qt, "DisplayRole", None)
    return node.data(role if role is not None else Qt.ItemDataRole.DisplayRole) or ""


def _alone(node):
    return type(node).__name__ == "QgsSymbolLegendNode"


def _list(value):
    if value in (None, ""):
        return []
    return [str(v) for v in value] if isinstance(value, (list, tuple)) else [str(value)]


def _paper_color(lay):
    c = QColor(lay.pageCollection().pageStyleSymbol().color())
    c.setAlpha(228)
    return c


def _covering(lay, item):
    """Nombre del texto, leyenda o escala que quedó tapado por el elemento que se movió (el mapa no cuenta)."""
    if isinstance(item, QgsLayoutItemMap) or not item.isVisible():
        return None
    x, y, w, h = _rect(item)
    for other in _items(lay):
        if other is item or not other.isVisible() or isinstance(other, QgsLayoutItemMap) or \
                _item_kind(other) in ("shape", "line", "other", "map") or not other.id():
            continue
        if isinstance(item, QgsLayoutItemLabel) and isinstance(other, QgsLayoutItemLabel):
            continue
        a, b, c, d = _rect(other)
        ox, oy = min(x + w, a + c) - max(x, a), min(y + h, b + d) - max(y, b)
        if ox > 2.0 and oy > 2.0 and ox * oy > 0.25 * min(w * h, c * d):
            return other.id()
    return None


def _make_room(lay, label):
    """Si el subtítulo cae sobre el mapa, el mapa baja su borde de arriba. Devuelve la función para deshacerlo."""
    x, y, w, h = _rect(label)
    for mp in [i for i in _items(lay) if isinstance(i, QgsLayoutItemMap)]:
        a, b, c, d = _rect(mp)
        over = y + h + 1.5 - b
        if 0 < over < d * 0.2 and x < a + c and a < x + w:
            # lo que está sobre el mapa cerca de su borde de arriba (el norte) baja con él
            riders = [i for i in _items(lay) if i not in (mp, label) and a <= _rect(i)[0] < a + c and
                      b - 0.5 <= _rect(i)[1] < b + over + 8.0 and _rect(i)[3] < d * 0.4]
            back = snapshot([mp] + riders)
            for i in riders:
                _move(i, _rect(i)[0], _rect(i)[1] + over)
            scale = mp.scale()
            mp.attemptResize(QgsLayoutSize(c, d - over, _mm()))
            _move(mp, a, b + over)
            mp.setScale(scale)
            return back
    return None


def _reflow(qtools, lay, size, orient):
    """Cambia la hoja de un layout hecho a mano y reacomoda todo en proporción."""
    from ..core.paper import oriented
    pages = lay.pageCollection().pages()
    old = [(p, p.pageSize()) for p in pages]
    w0, h0 = _page_size_mm(pages[0])
    if size:
        parsed = parse_paper(size)
        if not parsed:
            raise ToolError("No conozco el tamaño '%s'." % size)
        w, h = oriented(parsed[1], orient or ("horizontal" if w0 > h0 else "vertical"))
    else:
        w, h = (max(w0, h0), min(w0, h0)) if orient == "horizontal" else (min(w0, h0), max(w0, h0))
    items = [i for i in _items(lay) if i.page() == 0]
    undo = snapshot(items)
    boxes = [(i, _rect(i)) for i in items]
    for p in pages:
        p.setPageSize(QgsLayoutSize(w, h, _mm()))
    fx, fy = w / w0, h / h0
    for i, (x, y, iw, ih) in boxes:
        if isinstance(i, QgsLayoutItemMap) or iw > w0 * 0.5 and _item_kind(i) in ("label", "shape"):
            nw, nh = iw * fx, ih * (fy if isinstance(i, QgsLayoutItemMap) or _item_kind(i) == "shape" else 1.0)
            scale_ext = i.extent() if isinstance(i, QgsLayoutItemMap) else None
            i.attemptResize(QgsLayoutSize(nw, nh, _mm()))
            _move(i, x * fx, y * fy if nh != ih else min(y * fy, h - nh))
            if scale_ext is not None:
                i.zoomToExtent(scale_ext)
        else:                               # conserva su tamaño y su distancia al borde más cercano
            cx, cy = x + iw / 2.0, y + ih / 2.0
            nx = x if cx < w0 * 0.4 else w - (w0 - x) if cx > w0 * 0.6 else cx * fx - iw / 2.0
            ny = y if cy < h0 * 0.4 else h - (h0 - y) if cy > h0 * 0.6 else cy * fy - ih / 2.0
            _move(i, max(2.0, min(nx, w - iw - 2.0)), max(2.0, min(ny, h - ih - 2.0)))
    lay.refresh()
    qtools._push_undo("hoja de '%s'" % lay.name(),
                      lambda: ([p.setPageSize(s) for p, s in old], undo(), lay.refresh()))
    return "Cambié la hoja de '%s' a %.0f x %.0f mm y reacomodé sus elementos." % (lay.name(), w, h)
