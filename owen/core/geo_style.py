"""Simbología de las capas que salen de una carta: unidades (colores de la leyenda) y estructuras."""

COLORS = {"falla_normal": "#1a1a1a", "falla_inversa": "#1a1a1a", "falla_lateral": "#1a1a1a",
          "anticlinal": "#b0006a", "sinclinal": "#1f4fb4", "fractura": "#333333"}
NAMES = {"falla_normal": "Falla normal", "falla_inversa": "Falla inversa o cabalgadura",
         "falla_lateral": "Falla lateral", "anticlinal": "Eje de anticlinal", "sinclinal": "Eje de sinclinal",
         "fractura": "Fractura"}


def style_units(layer, styles, labels=False):
    from qgis.core import (QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsRendererCategory,
                           QgsPalLayerSettings, QgsVectorLayerSimpleLabeling, QgsTextFormat)
    cats, seen = [], set()
    for code, col, desc in styles:
        if code in seen:
            continue
        seen.add(code)
        sym = QgsFillSymbol.createSimple({"color": col, "outline_color": "#4d4d4d", "outline_width": "0.15"})
        cats.append(QgsRendererCategory(code, sym, ("%s — %s" % (code, desc)) if desc else code))
    layer.setRenderer(QgsCategorizedSymbolRenderer("clave", cats))
    pal = QgsPalLayerSettings()
    pal.fieldName = "clave"
    fmt = QgsTextFormat()
    fmt.setSize(7)
    pal.setFormat(fmt)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    layer.setLabelsEnabled(bool(labels))     # configuradas pero apagadas: el usuario las enciende si las quiere


def _interval(layer_obj):
    """Coloca las marcas a intervalos (API de QGIS 3.x y 4)."""
    try:
        from qgis.core import Qgis
        layer_obj.setPlacements(Qgis.MarkerLinePlacements(Qgis.MarkerLinePlacement.Interval))
        return
    except Exception:  # noqa: BLE001
        pass
    try:
        from qgis.core import QgsTemplatedLineSymbolLayerBase
        layer_obj.setPlacement(QgsTemplatedLineSymbolLayerBase.Interval)
    except Exception:  # noqa: BLE001
        pass


def _central(layer_obj):
    try:
        from qgis.core import Qgis
        layer_obj.setPlacements(Qgis.MarkerLinePlacements(Qgis.MarkerLinePlacement.CentralPoint))
        return
    except Exception:  # noqa: BLE001
        pass
    try:
        from qgis.core import QgsTemplatedLineSymbolLayerBase
        layer_obj.setPlacement(QgsTemplatedLineSymbolLayerBase.CentralPoint)
    except Exception:  # noqa: BLE001
        pass


def _marker(shape, size, color, angle=0.0):
    from qgis.core import QgsMarkerSymbol
    from qgis.PyQt.QtCore import QPointF  # noqa: F401
    return QgsMarkerSymbol.createSimple({"name": shape, "size": str(size), "color": color,
                                         "outline_color": color, "outline_width": "0.1", "angle": str(angle)})


def structure_symbol(kind, inferred):
    from qgis.core import QgsLineSymbol, QgsMarkerLineSymbolLayer
    from qgis.PyQt.QtCore import QPointF
    col = COLORS.get(kind, "#1a1a1a")
    props = {"line_color": col, "line_width": "0.3" if kind == "fractura" else "0.45", "capstyle": "round"}
    if inferred:
        props.update({"use_custom_dash": "1", "customdash": "2;1.2", "customdash_unit": "MM"})
    sym = QgsLineSymbol.createSimple(props)
    try:
        if kind == "falla_normal":
            try:
                from qgis.core import QgsHashedLineSymbolLayer
                h = QgsHashedLineSymbolLayer()
                _interval(h)
                h.setInterval(3.0)
                h.setHashLength(1.2)
                h.setOffset(0.6)
                h.setSubSymbol(QgsLineSymbol.createSimple({"line_color": col, "line_width": "0.3"}))
                sym.appendSymbolLayer(h)
            except Exception:  # noqa: BLE001
                ml = QgsMarkerLineSymbolLayer()
                _interval(ml)
                ml.setInterval(3.0)
                ml.setSubSymbol(_marker("line", 1.2, col, 90))
                sym.appendSymbolLayer(ml)
        elif kind == "falla_inversa":
            ml = QgsMarkerLineSymbolLayer()
            _interval(ml)
            ml.setInterval(4.0)
            ml.setOffset(0.6)
            ml.setSubSymbol(_marker("triangle", 1.6, col, 0))
            sym.appendSymbolLayer(ml)
        elif kind == "falla_lateral":
            # medias flechas paralelas a la falla, una a cada lado y en sentido opuesto (movimiento relativo)
            for off, ang, shift in ((1.0, 90, -1.6), (-1.0, -90, 1.6)):
                ml = QgsMarkerLineSymbolLayer()
                _central(ml)
                ml.setOffset(off)
                m = _marker("arrow", 3.2, col, ang)
                m.symbolLayer(0).setOffset(QPointF(0, shift))
                ml.setSubSymbol(m)
                sym.appendSymbolLayer(ml)
        elif kind in ("anticlinal", "sinclinal"):
            # flechas perpendiculares al eje: hacia afuera (anticlinal) o hacia el eje (sinclinal); en el centro
            # y repetidas en ejes largos
            out = kind == "anticlinal"
            for off, ang in ((1.9, 180 if out else 0), (-1.9, 0 if out else 180)):
                ml = QgsMarkerLineSymbolLayer()
                _interval(ml)
                ml.setInterval(45.0)
                ml.setOffsetAlongLine(22.0)
                ml.setOffset(off)
                ml.setSubSymbol(_marker("arrow", 3.4, col, ang))
                sym.appendSymbolLayer(ml)
    except Exception:  # noqa: BLE001 - si falla una decoración, queda la línea
        pass
    return sym


def style_structures(layer):
    """Una categoría por tipo (cierta e inferida), estén o no en la carta: si después agregas o editas una
    línea y le pones su tipo, toma su símbolo sola. El campo «tipo» queda como lista para elegir."""
    from qgis.core import QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsEditorWidgetSetup
    cats = []
    for kind in NAMES:
        for inf in (0, 1):
            label = NAMES[kind] + ((" inferida" if kind.startswith(("falla", "fractura")) else " inferido")
                                   if inf else "")
            cats.append(QgsRendererCategory("%s_%d" % (kind, inf), structure_symbol(kind, bool(inf)), label))
    layer.setRenderer(QgsCategorizedSymbolRenderer("concat(\"tipo\", '_', coalesce(\"inferida\", 0))", cats))
    try:
        i = layer.fields().indexOf("tipo")
        if i >= 0:
            layer.setEditorWidgetSetup(i, QgsEditorWidgetSetup("ValueMap", {"map": [{NAMES[k]: k} for k in NAMES]}))
        j = layer.fields().indexOf("inferida")
        if j >= 0:
            layer.setEditorWidgetSetup(j, QgsEditorWidgetSetup("CheckBox", {"CheckedState": "1",
                                                                             "UncheckedState": "0"}))
    except Exception:  # noqa: BLE001
        pass


def save_default(layer, name):
    """Guarda la simbología dentro del GeoPackage como la predeterminada: al volver a abrir el archivo (en
    cualquier proyecto o computadora) la capa aparece ya simbolizada."""
    try:
        if hasattr(layer, "saveStyleToDatabaseV2"):   # QGIS 3.40+ y 4.x
            layer.saveStyleToDatabaseV2(name, "Simbología de Geología MX", True, "")
        else:
            layer.saveStyleToDatabase(name, "Simbología de Geología MX", True, "")
        return True
    except Exception:  # noqa: BLE001
        return False
