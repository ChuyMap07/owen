"""Paletas de Sanzo Wada para estilizar el mapa: buscar combinaciones y aplicarlas a capas (categorías, clases o un
color por capa). Datos y créditos en core/wada.py y resources/palettes/CREDITOS_WADA.md."""

import os

from ..core import wada
from .registry import RISK_EDIT, RISK_READ, Param, ToolError

MAX_LAYERS = 20


def swatch_image(pals, path, labels=True):
    """Imagen con las combinaciones (una fila por combinación: su número y sus colores con nombre)."""
    from qgis.PyQt.QtCore import QRectF, Qt
    from qgis.PyQt.QtGui import QColor, QFont, QImage, QPainter
    # cabe en el panel del chat (~360 px): las celdas se reparten el ancho
    cols = max(len(p["colors"]) for p in pals)
    row_h, num_w, pad = 50, 40, 4
    cell_w = max(70, (356 - num_w - pad * 2) // cols)
    width = num_w + cell_w * cols + pad * 2
    height = row_h * len(pals) + pad * 2
    fmt = QImage.Format.Format_ARGB32 if hasattr(QImage, "Format") else QImage.Format_ARGB32
    img = QImage(width, height, fmt)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    try:
        hint = QPainter.RenderHint.Antialiasing if hasattr(QPainter, "RenderHint") else QPainter.Antialiasing
        p.setRenderHint(hint)
        center = Qt.AlignmentFlag.AlignCenter if hasattr(Qt, "AlignmentFlag") else Qt.AlignCenter
        left = (Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom) if hasattr(Qt, "AlignmentFlag") \
            else (Qt.AlignLeft | Qt.AlignBottom)
        no_pen = Qt.PenStyle.NoPen if hasattr(Qt, "PenStyle") else Qt.NoPen
        for i, pal in enumerate(pals):
            y = pad + i * row_h
            f = QFont()
            f.setPointSize(10)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor("#333333"))
            p.drawText(QRectF(pad, y, num_w - 6, row_h - 6), center, "%d" % pal["id"])
            for j, c in enumerate(pal["colors"]):
                x = pad + num_w + j * cell_w
                p.setPen(no_pen)
                p.setBrush(QColor(c["hex"]))
                p.drawRoundedRect(QRectF(x + 2, y + 2, cell_w - 4, row_h - 8), 6, 6)
                if labels:
                    small = QFont()
                    small.setPointSize(6 if cols >= 4 else 7)
                    p.setFont(small)
                    p.setPen(QColor("#ffffff") if c.get("L", wada.lch(c["hex"])[0]) < 60 else QColor("#222222"))
                    p.drawText(QRectF(x + 8, y + 4, cell_w - 14, row_h - 14), left,
                               "%s\n%s" % (c["name"], c["hex"]))
    finally:
        p.end()
    img.save(path)
    return path


def _img_path(name):
    from ..core import settings
    folder = os.path.join(settings.data_dir(), "paletas")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, name)


def register(qtools):
    reg = qtools.registry

    @reg.tool("find_color_palettes",
              "Busca combinaciones de color de Sanzo Wada (348 paletas armónicas de 2, 3 y 4 colores del «Dictionary "
              "of Color Combinations») por número, color (azules, ocres, verdes…), nombre de color de Wada o "
              "carácter (suave, vivo, terroso, cálido, frío, contraste, agua, vegetación) y muestra sus muestras.",
              [Param("query", "string", "qué buscar, p. ej. «azules suaves», «terroso», «combinación 120»",
                     required=False),
               Param("size", "integer", "número de colores de la combinación: 2, 3 o 4", required=False),
               Param("limit", "integer", "cuántas mostrar", required=False, default=6)],
              risk=RISK_READ,
              aliases={"busqueda": "query", "colores": "query", "texto": "query", "q": "query", "tamano": "size",
                       "n": "size", "cantidad": "limit"})
    def find_color_palettes(query=None, size=None, limit=6):
        limit = max(1, min(int(limit or 6), 12))
        size = int(size) if size not in (None, "", 0) else None
        if size is not None and size not in (2, 3, 4):
            raise ToolError("Las combinaciones de Wada tienen 2, 3 o 4 colores.")
        pals = wada.find(query or "", size=size, limit=limit)
        if not pals:
            raise ToolError("No encontré combinaciones de Wada para «%s»." % (query or ""))
        path = swatch_image(pals, _img_path("wada_busqueda.png"))
        lines = ["- **%s**" % wada.describe(p) for p in pals]
        msg = ("Combinaciones de Sanzo Wada%s:\n\n%s\n\nPídeme «aplica la combinación %d a <capa>» para usar una.\n\n%s"
               % ((" para «%s»" % query) if query else "", "\n".join(lines), pals[0]["id"], wada.CREDIT))
        return {"message": msg, "image": path,
                "palettes": [{"id": p["id"], "colors": [c["hex"] for c in p["colors"]]} for p in pals]}

    def _layers(layers):
        from qgis.core import QgsProject, QgsVectorLayer
        if layers:
            refs = layers if isinstance(layers, (list, tuple)) else [s for s in str(layers).split(",") if s.strip()]
            return [qtools.resolve_layer(r.strip() if isinstance(r, str) else r, vector=True) for r in refs]
        root = QgsProject.instance().layerTreeRoot()
        out = [n.layer() for n in root.findLayers()
               if n.isVisible() and isinstance(n.layer(), QgsVectorLayer) and n.layer().isSpatial()]
        if not out:
            raise ToolError("No hay capas vectoriales visibles en el mapa para aplicar la paleta.")
        return out[:MAX_LAYERS]

    def _paint(symbol, hex_color, geom):
        from qgis.PyQt.QtGui import QColor
        symbol.setColor(QColor(hex_color))
        edge = QColor(wada.darker(hex_color))
        if geom != 1:                       # polígonos y puntos: borde del mismo tono, más oscuro
            for i in range(symbol.symbolLayerCount()):
                sl = symbol.symbolLayer(i)
                if hasattr(sl, "setStrokeColor"):
                    sl.setStrokeColor(edge)
        return symbol

    def _geom(lyr):
        g = lyr.geometryType()
        return int(g.value) if hasattr(g, "value") else int(g)

    @reg.tool("apply_pastel_colors",
              "Pinta capas con colores pastel (lila, crema, amarillo, azul y verde), ideales para mapas estadísticos: un campo "
              "numérico por clases, un campo de texto por categorías, una capa que ya tiene clases conserva sus cortes, "
              "y una capa de polígonos sin campo queda con vecinos de distinto color.",
              [Param("layers", "array", "capas (por omisión, las vectoriales visibles)", required=False),
               Param("field", "string", "campo a representar (con una sola capa)", required=False),
               Param("colors", "string", "pastel | vivo | morada | azul | verde | morado | amarillo, o varios",
                     required=False, default="pastel"),
               Param("classes", "integer", "número de clases (3 a 9)", required=False, default=5)],
              risk=RISK_EDIT, aliases={"capa": "layers", "layer": "layers", "capas": "layers", "campo": "field",
                                       "palette": "colors", "paleta": "colors", "clases": "classes"})
    def apply_pastel_colors(layers=None, field=None, colors="pastel", classes=5):
        from qgis.core import (QgsCategorizedSymbolRenderer, QgsClassificationJenks, QgsGraduatedSymbolRenderer,
                               QgsSingleSymbolRenderer, QgsSymbol)
        from ..core import map_style, pastel
        from .map_effects import neighbor_symbol
        from .normed_layout_tools import _lang
        lyrs = _layers(layers)
        if field and len(lyrs) != 1:
            raise ToolError("Para pintar por «%s» dime una sola capa." % field)
        done = []

        def soft(symbol, hex_color, lyr):
            sym = symbol.clone()
            geom = _geom(lyr)
            if geom == 1:                   # una línea pastel muy clara no se ve: un tono más fuerte
                hex_color = wada.darker(hex_color, 0.8)
            sym.setColor(QColor(hex_color))
            for i in range(sym.symbolLayerCount()):
                sl = sym.symbolLayer(i)
                if geom != 1 and hasattr(sl, "setStrokeColor"):
                    sl.setStrokeColor(QColor("#FFFFFF" if geom == 2 else wada.darker(hex_color, 0.6)))
                    if geom == 2:
                        sl.setStrokeWidth(0.2 if lyr.featureCount() <= 400 else 0.06)
            return sym

        from qgis.PyQt.QtGui import QColor
        for pos, lyr in enumerate(lyrs):
            prev = lyr.renderer().clone() if lyr.renderer() else None
            new, what = None, ""
            if field:
                lyr, _note = qtools.layer_with_field(lyr, field)
                prev = lyr.renderer().clone() if lyr.renderer() else None
                name = qtools._field(lyr, field)
                meta = lyr.fields().at(lyr.fields().indexOf(name))
                values = [v for v in lyr.uniqueValues(lyr.fields().indexOf(name)) if v not in (None, "") and
                          str(v) != "NULL"]
                if not values:
                    raise ToolError("El campo '%s' no tiene valores en '%s'." % (name, lyr.name()))
                if meta.isNumeric() and len(values) > 1:
                    n = max(2, min(int(classes or 5), 9, len(values)))
                    new = QgsGraduatedSymbolRenderer(name)
                    new.setSourceSymbol(QgsSymbol.defaultSymbol(lyr.geometryType()))
                    new.setClassificationMethod(QgsClassificationJenks())
                    new.updateClasses(lyr, n)
                    for i, rg in enumerate(new.ranges()):
                        new.updateRangeLabel(i, map_style.range_label(rg.lowerValue(), rg.upperValue(), _lang()))
                else:
                    if len(values) > 60:
                        raise ToolError("«%s» tiene %d valores distintos: demasiados para distinguirlos por color."
                                        % (name, len(values)))
                    cats = QgsCategorizedSymbolRenderer.createCategories(
                        sorted(values, key=str), QgsSymbol.defaultSymbol(lyr.geometryType()), lyr, name)
                    new = QgsCategorizedSymbolRenderer(name, cats)
            elif prev is not None and prev.type() in ("graduatedSymbol", "categorizedSymbol"):
                new = prev.clone()
            if new is not None and new.type() == "graduatedSymbol":
                ranges = new.ranges()
                crosses = len(ranges) > 2 and ranges[0].lowerValue() < 0 < ranges[-1].upperValue()
                tones = pastel.ramp(colors, len(ranges), diverging=crosses)
                for i, rg in enumerate(ranges):
                    new.updateRangeSymbol(i, soft(rg.symbol(), tones[i], lyr))
                what = "«%s» por %s (%d clases)" % (lyr.name(), new.classAttribute(), len(ranges))
            elif new is not None:
                cats = new.categories()
                tones = pastel.categories(len(cats), colors)
                if new.classAttribute() == "bivariado":
                    from .map_effects import _biv_key
                    tones = [pastel.BIVARIATE.get(_biv_key(c.value()), t) for c, t in zip(cats, tones)]
                for i, cat in enumerate(cats):
                    new.updateCategorySymbol(i, soft(cat.symbol(), tones[i], lyr))
                what = "«%s» por %s (%d grupos)" % (lyr.name(), new.classAttribute(), len(cats))
            else:
                tones = pastel.categories(max(4, len(lyrs)), colors)
                sym = neighbor_symbol(lyr, pastel.categories(4, colors), "#FFFFFF",
                                      0.2 if lyr.featureCount() <= 400 else 0.06) if _geom(lyr) == 2 else None
                if sym is not None:
                    what = "«%s» (los vecinos no repiten color)" % lyr.name()
                else:
                    sym = soft(QgsSymbol.defaultSymbol(lyr.geometryType()), tones[pos % len(tones)], lyr)
                    what = "«%s»" % lyr.name()
                new = QgsSingleSymbolRenderer(sym)
                lyr.setCustomProperty("owen_color", sym.color().name())
            lyr.setRenderer(new)
            qtools._refresh(lyr)
            qtools._push_undo("colores de '%s'" % lyr.name(),
                              lambda lyr=lyr, prev=prev: (lyr.setRenderer(prev.clone()) if prev else None,
                                                          qtools._refresh(lyr)))
            done.append(what)
        return {"message": "Puse los colores a %s." % "; ".join(done), "layers": [ly.id() for ly in lyrs]}

    @reg.tool("apply_color_palette",
              "Estiliza el mapa con una combinación de Sanzo Wada: a una capa categorizada le da un color por "
              "categoría, a una graduada un degradado entre los colores de la combinación, y a varias capas de "
              "símbolo único un color por capa (bordes del mismo tono, más oscuros). Con «field» pinta la capa por "
              "ese campo: grupos si es texto, clases en degradado si es numérico. Sin capas: las capas vectoriales visibles. Sin combinación: la mejor para «query».",
              [Param("palette", "integer", "número de combinación de Wada (1 a 348)", required=False),
               Param("query", "string", "si no hay número: qué colores o carácter (p. ej. «azules suaves», "
                                        "«terroso», «contraste»)", required=False),
               Param("layers", "array", "capas a estilizar (por omisión, las vectoriales visibles)", required=False),
               Param("field", "string", "campo a representar (con una sola capa)", required=False)],
              risk=RISK_EDIT,
              aliases={"paleta": "palette", "combinacion": "palette", "numero": "palette", "id": "palette",
                       "colores": "query", "busqueda": "query", "estilo": "query", "capa": "layers",
                       "layer": "layers", "capas": "layers", "campo": "field"})
    def apply_color_palette(palette=None, query=None, layers=None, field=None):
        from qgis.core import (QgsCategorizedSymbolRenderer, QgsGraduatedSymbolRenderer, QgsSingleSymbolRenderer,
                               QgsSymbol)
        pid = None
        if palette not in (None, ""):
            pid = wada.number_in("#%s" % palette) if str(palette).strip().isdigit() else wada.number_in(str(palette))
            if not pid:
                raise ToolError("Las combinaciones de Wada van del 1 al %d." % wada.TOTAL)
        elif query:
            pid = wada.number_in(query)
        lyrs = _layers(layers)
        if field and len(lyrs) != 1:
            raise ToolError("Para categorizar por «%s» dime una sola capa." % field)
        done, used_ids = [], set()

        def remember(lyr):
            prev = lyr.renderer().clone() if lyr.renderer() else None
            qtools._push_undo("paleta de '%s'" % lyr.name(),
                              lambda: (lyr.setRenderer(prev.clone()) if prev else None, qtools._refresh(lyr)))

        singles = []
        for lyr in lyrs:
            ren = lyr.renderer()
            geom = _geom(lyr)
            if field:
                lyr2, note = qtools.layer_with_field(lyr, field)
                fname = qtools._field(lyr2, field)
                values = sorted(lyr2.uniqueValues(lyr2.fields().indexOf(fname)), key=lambda v: str(v))
                if not values:
                    raise ToolError("El campo '%s' no tiene valores en '%s'." % (fname, lyr2.name()))
                if lyr2.fields().at(lyr2.fields().indexOf(fname)).isNumeric() and len(values) > 12:
                    # muchos números distintos: clases en degradado, no un color para cada uno
                    from qgis.core import QgsClassificationJenks
                    from ..core import map_style
                    from .normed_layout_tools import _lang
                    new = QgsGraduatedSymbolRenderer(fname)
                    new.setSourceSymbol(QgsSymbol.defaultSymbol(lyr2.geometryType()))
                    new.setClassificationMethod(QgsClassificationJenks())
                    new.updateClasses(lyr2, 5)
                    ids, _base, _names = wada.pick(1, query or "", pid)
                    ranges = new.ranges()
                    hexes = wada.spread([c["hex"] for c in wada.palette(ids[0])["colors"]], len(ranges))
                    for k, rg in enumerate(ranges):
                        new.updateRangeSymbol(k, _paint(rg.symbol().clone(), hexes[k], geom))
                        new.updateRangeLabel(k, map_style.range_label(rg.lowerValue(), rg.upperValue(), _lang()))
                    remember(lyr2)
                    lyr2.setRenderer(new)
                    qtools._refresh(lyr2)
                    used_ids.add(ids[0])
                    done.append("«%s» por %s (%d clases en degradado)" % (lyr2.name(), fname, len(ranges)))
                    continue
                if len(values) > 60:
                    raise ToolError("«%s» tiene %d valores distintos: demasiados para una paleta de Wada."
                                    % (fname, len(values)))
                ids, hexes, _names = wada.pick(len(values), query or "", pid)
                cats = QgsCategorizedSymbolRenderer.createCategories(values, QgsSymbol.defaultSymbol(lyr2.geometryType()),
                                                                     lyr2, fname)
                for cat, h in zip(cats, hexes):
                    cat.setSymbol(_paint(cat.symbol().clone(), h, geom))
                remember(lyr2)
                lyr2.setRenderer(QgsCategorizedSymbolRenderer(fname, cats))
                qtools._refresh(lyr2)
                used_ids.update(ids)
                done.append("«%s» por %s (%d categorías)" % (lyr2.name(), fname, len(values)))
                continue
            if isinstance(ren, QgsCategorizedSymbolRenderer) and ren.categories():
                new = ren.clone()
                ids, hexes, _names = wada.pick(len(new.categories()), query or "", pid)
                for k, cat in enumerate(new.categories()):
                    new.updateCategorySymbol(k, _paint(cat.symbol().clone(), hexes[k], geom))
                remember(lyr)
                lyr.setRenderer(new)
                qtools._refresh(lyr)
                used_ids.update(ids)
                done.append("«%s» (%d categorías)" % (lyr.name(), len(new.categories())))
            elif isinstance(ren, QgsGraduatedSymbolRenderer) and ren.ranges():
                new = ren.clone()
                ids, base, _names = wada.pick(1, query or "", pid)
                pal = wada.palette(ids[0])
                hexes = wada.ramp([c["hex"] for c in pal["colors"]], len(new.ranges()))
                for k, rg in enumerate(new.ranges()):
                    new.updateRangeSymbol(k, _paint(rg.symbol().clone(), hexes[k], geom))
                remember(lyr)
                lyr.setRenderer(new)
                qtools._refresh(lyr)
                used_ids.add(ids[0])
                done.append("«%s» (%d clases en degradado)" % (lyr.name(), len(new.ranges())))
            else:
                singles.append(lyr)
        if singles:
            ids, hexes, names = wada.pick(len(singles), query or "", pid)
            # las capas de abajo (polígonos de fondo) toman los colores claros; líneas y puntos, los oscuros
            order = sorted(range(len(singles)), key=lambda i: (_geom(singles[i]) != 2, i))
            by_light = sorted(hexes, key=lambda h: -wada.lch(h)[0])
            for rank, i in enumerate(order):
                lyr = singles[i]
                ren = lyr.renderer()
                sym = ren.symbol().clone() if isinstance(ren, QgsSingleSymbolRenderer) and ren.symbol() \
                    else QgsSymbol.defaultSymbol(lyr.geometryType())
                h = by_light[rank]
                remember(lyr)
                lyr.setRenderer(QgsSingleSymbolRenderer(_paint(sym, h, _geom(lyr))))
                qtools._refresh(lyr)
                nm = names[hexes.index(h)]
                done.append("«%s» → %s %s" % (lyr.name(), nm, h))
            used_ids.update(ids)
        main = sorted(used_ids)
        pal = wada.palette(pid or main[0]) if (pid or main) else None
        head = ("Apliqué la combinación %s de Sanzo Wada" % ("n.º %d" % pal["id"])) if pal else "Apliqué colores de Wada"
        if len(main) > 1 and not pid:
            head += " (completada con colores de las combinaciones %s)" % ", ".join(str(i) for i in main[1:])
        elif len(main) > 1:
            head += " (completada con colores de las combinaciones %s)" % ", ".join(
                str(i) for i in main if i != pid)
        path = swatch_image([pal], _img_path("wada_aplicada.png")) if pal else None
        msg = "%s:\n\n%s\n\n%s" % (head, "\n".join("- " + d for d in done), wada.CREDIT)
        out = {"message": msg, "palette": pal["id"] if pal else None, "layers": [l.id() for l in lyrs]}
        if path:
            out["image"] = path
        return out
