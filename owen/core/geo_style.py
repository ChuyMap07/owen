"""Simbología de las capas que salen de una carta: unidades (colores de la leyenda) y estructuras."""

COLORS = {"falla_normal": "#1a1a1a", "falla_inversa": "#1a1a1a", "falla_lateral": "#1a1a1a",
          "falla": "#1a1a1a", "falla_fractura": "#6b4a2b", "anticlinal": "#b0006a", "sinclinal": "#1f4fb4",
          "anticlinal_recumbente": "#b0006a", "sinclinal_recumbente": "#1f4fb4", "fractura": "#333333",
          "dique": "#c0392b"}
NAMES = {"falla_normal": "Falla normal", "falla_inversa": "Falla inversa o cabalgadura",
         "falla_lateral": "Falla lateral", "falla": "Falla", "falla_fractura": "Falla o fractura (sin símbolo)",
         "anticlinal": "Eje de anticlinal", "sinclinal": "Eje de sinclinal",
         "anticlinal_recumbente": "Eje de anticlinal recumbente",
         "sinclinal_recumbente": "Eje de sinclinal recumbente", "fractura": "Fractura", "dique": "Dique"}


def style_units(layer, styles, labels=False, hatches=None):
    from qgis.core import (QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsLinePatternFillSymbolLayer, QgsRendererCategory,
                           QgsPalLayerSettings, QgsVectorLayerSimpleLabeling, QgsTextFormat)
    cats, seen = [], set()
    # Hay cartas con la misma clave en dos colores (una por cuenca, p. ej. KaceCz-Do en E14-B65): se separan
    colors = {}
    for code, col, _desc in styles:
        colors.setdefault(code, set()).add(col)
    split = any(len(c) > 1 for c in colors.values())
    for code, col, desc in styles:
        value = "%s|%s" % (code, col) if split else code
        if value in seen:
            continue
        seen.add(value)
        sym = QgsFillSymbol.createSimple({"color": col, "outline_color": "#4d4d4d", "outline_width": "0.15"})
        if (code, col) in (hatches or {}):       # la carta le pone un rayado encima a la unidad
            ink, angle, gap, width = hatches[code, col]
            sym.appendSymbolLayer(QgsLinePatternFillSymbolLayer.create(
                {"angle": str(angle), "distance": str(gap), "color": ink, "line_width": str(width)}))
        cats.append(QgsRendererCategory(value, sym, ("%s — %s" % (code, desc)) if desc else code))
    layer.setRenderer(QgsCategorizedSymbolRenderer(
        "concat(\"clave\", '|', \"color\")" if split else "clave", cats))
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


def _fold(path, heads):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-10 -10 20 20"><path d="%s" fill="none" stroke="COLOR" '
            'stroke-width="1.4"/><path d="%s" fill="COLOR"/></svg>' % (path, heads))


# El eje corre de izquierda a derecha. Recumbente: arco con las dos puntas del lado al que inclinan los flancos.
_HOOK = _fold("M-5,6 V0 A5,5 0 0 1 5,0 V6", "M-7.4,4 H-2.6 L-5,9 Z M2.6,4 H7.4 L5,9 Z")
_FOLDS = {"anticlinal": _fold("M0,-6 V6", "M-2.6,-5 H2.6 L0,-10 Z M-2.6,5 H2.6 L0,10 Z"),
          "sinclinal": _fold("M0,-10 V-5 M0,10 V5", "M-2.6,-6 H2.6 L0,-1 Z M-2.6,6 H2.6 L0,1 Z"),
          "anticlinal_recumbente": _HOOK, "sinclinal_recumbente": _HOOK}
# Símbolos de medición con el norte arriba: la barra es el rumbo y la rayita, hacia la derecha, el echado.
_BAR = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-10 -10 20 20"><g stroke="%s" stroke-width="1.5" '
        'fill="%s">%s</g></svg>')
_MARKS = {"echado": '<path d="M0,-9 V9 M0,0 H4.5"/>', "vertical": '<path d="M0,-9 V9 M-4,0 H4"/>',
          "horizontal": '<circle r="5" fill="none"/><path d="M0,-9 V9 M-9,0 H9"/>',
          "rumbo": '<path d="M0,-9 V9"/>', "foliacion": '<path d="M0,-9 V9"/><path d="M0,-3.5 L5.5,0 L0,3.5 Z"/>'}
MEASURE_RULES = (
    ("echado", "Rumbo y echado", "\"dir_echado\" IS NOT NULL AND \"echado\" > 0 AND \"tipo\" <> 'foliacion'"),
    ("foliacion", "Foliación", "\"tipo\" = 'foliacion' AND \"echado\" IS NOT NULL"),
    ("vertical", "Echado vertical", "\"echado\" = 90 AND \"dir_echado\" IS NULL AND \"tipo\" <> 'foliacion'"),
    ("horizontal", "Capas horizontales", "\"echado\" = 0 AND \"tipo\" <> 'foliacion'"),
    ("rumbo", "Sólo rumbo (sin dirección del echado)", "ELSE"))


# Lo que no es estratificación lleva su propio dibujo y color, para no leer una fractura como si fuera una capa:
# (tipos, etiqueta, etiqueta si es vertical, color, dibujo inclinado, dibujo vertical).
MEASURE_TYPES = (
    (("fractura",), "Fractura", "Fractura vertical", "#1f4e79", '<path d="M0,-9 V9"/><path d="M0,-4 H3 V4 H0 Z"/>',
     '<path d="M0,-9 V9"/><path d="M-1.8,-4 H1.8 V4 H-1.8 Z"/>'),
    (("falla",), "Plano de falla", "Plano de falla vertical", "#c1121f", '<path d="M0,-9 V9 M0,-2 H5 M0,2 H5"/>',
     '<path d="M0,-9 V9 M-4.5,-2 H4.5 M-4.5,2 H4.5"/>'),
    (("veta", "mineral"), "Veta, dique o cuerpo mineral", "Veta, dique o cuerpo mineral vertical", "#7b2cbf",
     '<path d="M0,-9 V9"/><path d="M0,0 L3,-3 L6,0 L3,3 Z"/>', '<path d="M0,-9 V9"/><path d="M-4,0 L0,-4 L4,0 L0,4 Z"/>'),
    (("pseudoestratificacion",), "Pseudoestratificación", None, "#7a1f1f",
     '<path d="M0,-9 V9 M-3.5,0 H5"/><path d="M5,-2 L9,0 L5,2 Z" fill="none"/>', ""),
    (("flujo",), "Flujo de lava", None, "#7a1f1f",
     '<path d="M0,-4.5 V4.5 M0,-2 H7 M0,2 H7"/><path d="M4.5,-4.5 L9,0 L4.5,4.5" fill="none"/>', ""),
    (("foliacion_magmatica",), "Foliación magmática", None, "#7a1f1f",
     '<path d="M0,-9 V9"/><path d="M0,-4.5 L7.5,0 L0,4.5 Z M1.8,-1.6 L4.5,0 L1.8,1.6 Z" fill="none"/>', ""))


CHECK_RULE = ("Revisar: la carta dibuja otro valor", "\"comparacion\" = 'distinta'")


def measure_rules():
    """[(etiqueta, expresión, color, dibujo)] de todos los tipos; el último es «lo demás». Cada capa se queda
    con las que usa (only_present)."""
    own = []
    for types, label, upright, col, mark, mark_v in MEASURE_TYPES:
        these = "\"tipo\" IN (%s)" % ", ".join("'%s'" % t for t in types)
        own.append((label, these + " AND \"dir_echado\" IS NOT NULL AND \"echado\" > 0", col, mark))
        if upright:
            own.append((upright, these + " AND \"echado\" = 90 AND \"dir_echado\" IS NULL", col, mark_v))
    # QGIS aplica todas las reglas que se cumplen: las generales dejan fuera lo que ya tiene la suya
    taken = " AND NOT (%s)" % " OR ".join("(%s)" % e for _l, e, _c, _m in own)
    return own + [(label, e if e == "ELSE" else e + taken, "#7a1f1f", _MARKS[key]) for key, label, e in MEASURE_RULES]


def _svg(text):
    import base64
    return "base64:" + base64.b64encode(text.encode("utf-8")).decode("ascii")


def _measure_children():
    """Las reglas de simbología de todos los tipos de medición."""
    from qgis.core import QgsMarkerSymbol, QgsProperty, QgsRuleBasedRenderer, QgsSvgMarkerSymbolLayer, QgsSymbolLayer
    prop = getattr(QgsSymbolLayer, "Property", QgsSymbolLayer)
    angle = getattr(prop, "Angle", None) or getattr(prop, "PropertyAngle", None)
    out = []
    for label, expr, tint, mark in measure_rules():
        sl = QgsSvgMarkerSymbolLayer(_svg(_BAR % (tint, tint, mark)), 5.0)
        sl.setDataDefinedProperty(angle, QgsProperty.fromExpression("coalesce(\"rumbo\", 0)"))
        sym = QgsMarkerSymbol()
        sym.changeSymbolLayer(0, sl)
        rule = QgsRuleBasedRenderer.Rule(sym, 0, 0, "" if expr == "ELSE" else expr, label)
        if expr == "ELSE":
            rule.setIsElse(True)
        out.append(rule)
    ring = QgsMarkerSymbol.createSimple({"name": "circle", "color": "0,0,0,0", "outline_color": "#e60000",
                                         "outline_width": "0.6", "size": "7"})
    out.append(QgsRuleBasedRenderer.Rule(ring, 0, 0, CHECK_RULE[1], CHECK_RULE[0]))
    return out


def style_measures(layer):
    """Datos estructurales: el símbolo gira con el rumbo (regla de la mano derecha) y muestra el echado."""
    from qgis.core import (QgsPalLayerSettings, QgsRuleBasedRenderer, QgsTextBufferSettings, QgsTextFormat,
                           QgsVectorLayerSimpleLabeling)
    from qgis.PyQt.QtGui import QColor
    col = "#7a1f1f"
    root = QgsRuleBasedRenderer.Rule(None)
    for rule in _measure_children():
        root.appendChild(rule)
    layer.setRenderer(QgsRuleBasedRenderer(root))
    only_present(layer)
    pal = QgsPalLayerSettings()
    pal.fieldName = "to_string(round(\"echado\"))"
    pal.isExpression = True
    fmt = QgsTextFormat()
    fmt.setSize(6.5)
    fmt.setColor(QColor(col))
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setSize(0.5)
    buf.setColor(QColor("white"))
    fmt.setBuffer(buf)
    pal.setFormat(fmt)
    pal.dist = 0.8
    layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    layer.setLabelsEnabled(True)             # el número del echado es parte del símbolo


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
        elif kind in _FOLDS:
            # un solo símbolo centrado en el eje, repetido en ejes largos
            from qgis.core import QgsMarkerSymbol, QgsSvgMarkerSymbolLayer
            ml = QgsMarkerLineSymbolLayer()
            _interval(ml)
            ml.setInterval(45.0)
            ml.setOffsetAlongLine(22.0)
            m = QgsMarkerSymbol()
            m.changeSymbolLayer(0, QgsSvgMarkerSymbolLayer(_svg(_FOLDS[kind].replace("COLOR", col)), 5.0))
            ml.setSubSymbol(m)
            sym.appendSymbolLayer(ml)
    except Exception:  # noqa: BLE001 - si falla una decoración, queda la línea
        pass
    return sym


_KEY = "concat(\"tipo\", '_', coalesce(\"inferida\", 0))"
_ORDER = ["%s_%d" % (kind, inf) for kind in NAMES for inf in (0, 1)]


def _category(value):
    from qgis.core import QgsRendererCategory
    kind, inf = value[:-2], value.endswith("_1")
    label = NAMES[kind] + ((" inferida" if kind.startswith(("falla", "fractura")) else " inferido") if inf else "")
    return QgsRendererCategory(value, structure_symbol(kind, inf), label)


def _is_structures(layer):
    from qgis.core import QgsCategorizedSymbolRenderer
    r = layer.renderer()
    return isinstance(r, QgsCategorizedSymbolRenderer) and r.classAttribute() == _KEY


def _is_measures(layer):
    from qgis.core import QgsRuleBasedRenderer
    names = layer.fields().names()
    return isinstance(layer.renderer(), QgsRuleBasedRenderer) and "dir_echado" in names and "echado" in names


def _matcher(layer):
    """Función (regla, entidad) → si la regla la dibuja, sin contar las de «lo demás»."""
    from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils
    ctx = QgsExpressionContext()
    ctx.appendScopes(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    ctx.setFields(layer.fields())
    ready = {}

    def match(rule, feature):
        text = rule.filterExpression()
        if rule.isElse():
            return False
        if not text:
            return True
        if text not in ready:
            ready[text] = QgsExpression(text)
            ready[text].prepare(ctx)
        ctx.setFeature(feature)
        return bool(ready[text].evaluate(ctx))
    return match


def _used_rules(layer, rules, features):
    """Posiciones de las reglas que dibujan alguna de esas entidades. El aviso en rojo no cuenta como símbolo."""
    match, used = _matcher(layer), set()
    other = [i for i, r in enumerate(rules) if r.isElse()]
    for f in features:
        hits = [i for i, r in enumerate(rules) if match(r, f)]
        used.update(hits)
        if not any(rules[i].filterExpression() != CHECK_RULE[1] for i in hits):
            used.update(other)
    return used


def only_present(layer):
    """Deja en la simbología sólo lo que la carta sí trae (pedido del usuario): sin cabalgaduras no aparece su
    símbolo. No toca los colores ni las categorías que haya agregado la persona."""
    if _is_structures(layer):
        from qgis.core import QgsFeatureRequest
        names = layer.fields().names()
        got = set()
        for f in layer.getFeatures(QgsFeatureRequest().setSubsetOfAttributes(
                [names.index("tipo"), names.index("inferida")])):
            got.add(_value(f))
        r = layer.renderer().clone()
        cats = r.categories()
        for i in range(len(cats) - 1, -1, -1):
            if cats[i].value() in _ORDER and cats[i].value() not in got:
                r.deleteCategory(i)
        layer.setRenderer(r)
    elif _is_measures(layer):
        r = layer.renderer().clone()
        root = r.rootRule()
        used = _used_rules(layer, root.children(), layer.getFeatures())
        for i in range(len(root.children()) - 1, -1, -1):
            if i not in used:
                root.removeChildAt(i)
        layer.setRenderer(r)


def _value(feature):
    try:
        inferred = int(feature["inferida"] or 0)
    except (TypeError, ValueError):        # NULL de QGIS
        inferred = 0
    return "%s_%d" % (feature["tipo"], inferred)


def _add_missing(layer, fid):
    """La persona dibujó o cambió algo de un tipo que la carta no traía: agrega su símbolo para que se vea."""
    f = layer.getFeature(fid)
    if not f.isValid():
        return
    if _is_structures(layer):
        value, r = _value(f), layer.renderer().clone()
        cats = r.categories()
        have = [c.value() for c in cats]
        if value not in _ORDER or value in have:
            return
        r.addCategory(_category(value))
        after = [i for i, v in enumerate(have) if v in _ORDER and _ORDER.index(v) > _ORDER.index(value)]
        if after:
            r.moveCategory(len(have), after[0])
    elif _is_measures(layer):
        r = layer.renderer().clone()
        root = r.rootRule()
        rules = _measure_children()
        have = {c.label() for c in root.children()}
        new = [i for i in sorted(_used_rules(layer, rules, [f])) if rules[i].label() not in have]
        if not new:
            return
        for i in new:
            root.appendChild(rules[i].clone())
    else:
        return
    layer.setRenderer(r)
    layer.triggerRepaint()


def follow(layers):
    """Conecta las capas de estructuras y mediciones que entran al proyecto (nuevas o de un proyecto guardado)."""
    from qgis.core import QgsVectorLayer
    for layer in layers:
        if not isinstance(layer, QgsVectorLayer) or not (_is_structures(layer) or _is_measures(layer)):
            continue

        def added(fid, layer=layer):
            _add_missing(layer, fid)

        def changed(fid, _index, _new, layer=layer):
            _add_missing(layer, fid)
        layer.featureAdded.connect(added)
        layer.attributeValueChanged.connect(changed)


def style_structures(layer):
    """Una categoría por tipo (cierta e inferida) de los que hay en la carta. El campo «tipo» queda como lista con
    todos para elegir; si después agregas una línea de otro tipo, `follow` le pone su símbolo."""
    from qgis.core import QgsCategorizedSymbolRenderer, QgsEditorWidgetSetup
    layer.setRenderer(QgsCategorizedSymbolRenderer(_KEY, [_category(v) for v in _ORDER]))
    only_present(layer)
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


# Un rayado por alteración dominante, sin relleno, para que se vea la unidad de abajo: (abreviaturas, color, ángulo)
ALTERATION = ((("SILI",), "#c1121f", 45), (("ARGI", "CAOL"), "#1d6fb8", 135), (("FILI", "SERI"), "#7b2cbf", 0), (("POTA", "SKAR"), "#d63384", 90),
              (("PROP", "CLOR", "EPID", "CARB"), "#2b8a3e", 45), (("OXID", "HEMA", "PIRI"), "#c2570c", 135))


def style_alteration(layer):
    """Una categoría por cada combinación de alteración que trae la carta."""
    from qgis.core import QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsLinePatternFillSymbolLayer, QgsRendererCategory
    kinds = {}
    for f in layer.getFeatures():
        kinds.setdefault(str(f["tipo"] or ""), str(f["rotulo"] or "").split("-"))
    cats = []
    for kind in sorted(kinds):
        ink, angle = next(((c, a) for codes, c, a in ALTERATION if set(codes) & set(kinds[kind])), ("#4d4d4d", 45))
        sym = QgsFillSymbol.createSimple({"style": "no", "outline_color": ink, "outline_width": "0.35", "outline_style": "dash"})
        sym.appendSymbolLayer(QgsLinePatternFillSymbolLayer.create({"angle": str(angle), "distance": "1.6", "color": ink, "line_width": "0.2"}))
        cats.append(QgsRendererCategory(kind, sym, kind[:1].upper() + kind[1:]))
    layer.setRenderer(QgsCategorizedSymbolRenderer("tipo", cats))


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
