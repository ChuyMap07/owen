"""Revisor cartográfico (A1): «Revisa mi mapa» y «Corrige mi mapa».

review_map sólo mira y devuelve la lista; fix_map revisa y corrige lo que se puede hacer solo (agrega título,
escala, norte, leyenda y fuente que falten; colores aptos para daltonismo; etiquetas que no se enciman; nombres
limpios y menos decimales en la leyenda) y deja todo en UN paso de «deshacer». Las cuentas están en
core/map_review.py.
"""

from qgis.core import QgsProject

from ..core import map_review as R
from .qgis_tools import own_layers
from .registry import RISK_EDIT, RISK_READ, Param, ToolError


def _layout_items(lay):
    from .layout_tools import _items, _item_kind
    return [(i, _item_kind(i)) for i in _items(lay)]


def _font_size(label):
    try:
        return float(label.textFormat().size())
    except AttributeError:
        try:
            return float(label.font().pointSizeF())
        except Exception:  # noqa: BLE001
            return 10.0


def _is_north(item, kind):
    if kind == "north":
        return True
    if kind == "picture":
        path = (item.picturePath() or "").lower()
        return any(w in path for w in ("north", "norte", "nord", "arrow"))
    if kind == "label":
        return item.text().strip() in ("N", "↑", "↑ N", "N ↑", "▲ N", "▲\nN", "N\n▲")
    return False


def _map_layers(qtools, lay):
    """Capas que se ven en el mapa del layout (o en el lienzo si no hay layout), en el orden del panel."""
    root = QgsProject.instance().layerTreeRoot()
    if lay is not None:
        from qgis.core import QgsLayoutItemMap
        maps = [i for i in lay.items() if isinstance(i, QgsLayoutItemMap)]
        if maps and maps[0].keepLayerSet() and maps[0].layers():
            return [l for l in maps[0].layers() if l is not None]
    return [n.layer() for n in root.findLayers() if n.isVisible() and n.layer() is not None]


def _pick_layout(layout):
    from .layout_tools import _manager, resolve_layout
    layouts = _manager().printLayouts()
    if not layouts:
        if layout:
            raise ToolError("El proyecto no tiene layouts.")
        return None, ""
    try:
        return resolve_layout(layout), ""
    except ToolError:
        if layout:
            raise
        lay = layouts[-1]          # varios y no dijo cuál: el más reciente
        return lay, "Hay varios layouts; revisé el último, «%s»." % lay.name()


def _colors_of(renderer):
    """(tipo, [(etiqueta, color hex)]) del renderizador de una capa vectorial."""
    kind = renderer.type() if renderer is not None else ""
    out = []
    if kind == "categorizedSymbol":
        for c in renderer.categories():
            if c.symbol() is not None and c.renderState() and str(c.value()) not in ("", "NULL"):
                out.append((c.label() or str(c.value()), c.symbol().color().name()))
    elif kind == "graduatedSymbol":
        for r in sorted(renderer.ranges(), key=lambda r: r.lowerValue()):
            if r.symbol() is not None:
                out.append((r.label(), r.symbol().color().name()))
    elif kind == "singleSymbol" and renderer.symbol() is not None:
        out.append(("", renderer.symbol().color().name()))
    return kind, out


def _geom(layer):
    try:
        val = int(getattr(layer.geometryType(), "value", layer.geometryType()))
    except (TypeError, ValueError):
        return "otro"
    return {0: "punto", 1: "linea", 2: "poligono"}.get(val, "otro")


def _refresh(qtools, layer):
    layer.triggerRepaint()
    try:
        qtools.iface.layerTreeView().refreshLayerSymbology(layer.id())
    except Exception:  # noqa: BLE001
        pass


def _keep_renderer(qtools, layer, undo):
    prev = layer.renderer().clone()

    def restore(layer=layer, prev=prev):
        layer.setRenderer(prev.clone())
        _refresh(qtools, layer)
    undo.append(restore)


def _check_colors(qtools, layers, fix, issues, undo):
    """Colores que se confunden, rampas arcoíris, códigos y decimales en la leyenda."""
    from qgis.core import QgsVectorLayer
    singles = {}
    for layer in layers:
        if not isinstance(layer, QgsVectorLayer) or not layer.isSpatial():
            continue
        renderer = layer.renderer()
        kind, items = _colors_of(renderer)
        name = layer.name()
        if kind == "singleSymbol" and items:
            singles.setdefault(_geom(layer), []).append((name, items[0][1]))
            continue
        if kind == "categorizedSymbol" and len(items) >= 2:
            labels = [t for t, _c in items]
            if R.coded_labels(labels):
                issues.append(R.issue("nombres", "La leyenda de «%s» muestra códigos (%s) en vez de nombres." % (
                    name, ", ".join(labels[:4])), "Propiedades › Simbología › doble clic en cada etiqueta y escribe "
                    "su nombre."))
            probs = R.palette_problems(items)
            if not probs["normal"] and not probs["cvd"]:
                continue
            many = len(items) > 8
            if probs["normal"]:
                d, a, b = probs["normal"]
                text = "En «%s» las clases «%s» y «%s» tienen colores casi iguales." % (name, a, b)
            else:
                kinds = [R.CVD_NAMES[k] for k in ("deutan", "protan", "tritan") if k in probs["cvd"]]
                d, a, b = next(iter(probs["cvd"].values()))
                text = "En «%s» las clases «%s» y «%s» se confunden con daltonismo: %s." % (name, a, b,
                                                                                         ", ".join(kinds))
            if many:
                issues.append(R.issue("colores", text + " Con %d categorías es difícil distinguirlas todas." %
                                      len(items), "Agrupa las categorías (8 o menos se leen bien) o etiqueta las "
                                      "clases sobre el mapa."))
                continue
            done = False
            if fix:
                done = _okabe_ito(qtools, layer, undo)
            issues.append(R.issue("colores", text + (" Le puse la paleta de Okabe-Ito, que se distingue con "
                                                     "cualquier tipo de daltonismo." if done else ""),
                                  None if done else "Usa colores con distinto tono y claridad (p. ej. la paleta de "
                                  "Okabe-Ito).", fixed=done, auto=True))
        elif kind == "graduatedSymbol" and len(items) >= 2:
            labels = [t for t, _c in items]
            if R.too_many_decimals(labels):
                done = fix and _round_labels(qtools, layer, undo)
                issues.append(R.issue("nombres", "La leyenda de «%s» muestra demasiados decimales (%s)." % (
                    name, labels[0]) + (" Los redondeé." if done else ""),
                    None if done else "Propiedades › Simbología › Formato de la leyenda › Precisión.",
                    fixed=done, auto=True))
            ramp = R.ramp_problems([c for _t, c in items])
            if not ramp["monotonic"] or ramp["close"]:
                text = ("La rampa de «%s» no va de claro a oscuro (tipo arcoíris): se lee mal y confunde con "
                        "daltonismo." % name) if not ramp["monotonic"] else \
                    ("En «%s» dos clases vecinas tienen casi el mismo color." % name)
                done = fix and _sequential_ramp(qtools, layer, undo)
                issues.append(R.issue("colores", text + (" Le puse una rampa de claro a oscuro (amarillo → azul)."
                                                         if done else ""),
                                      None if done else "Simbología › Graduado › elige una rampa de un solo tono "
                                      "o de claro a oscuro.", fixed=done, auto=True))
    for geom, items in singles.items():
        if len(items) < 2:
            continue
        probs = R.palette_problems(items)
        if probs["normal"]:
            d, a, b = probs["normal"]
            issues.append(R.issue("colores", "Las capas «%s» y «%s» tienen casi el mismo color." % (a, b),
                                  "Cambia el color de una de ellas (clic derecho › Estilos, o «pinta la capa %s de "
                                  "…»)." % b))
        elif probs["cvd"]:
            kind, (d, a, b) = next(iter(probs["cvd"].items()))
            issues.append(R.issue("colores", "Las capas «%s» y «%s» se confunden con daltonismo: %s." % (
                a, b, R.CVD_NAMES[kind]), "Cambia una por un color más claro u oscuro, no sólo de otro tono."))


def _okabe_ito(qtools, layer, undo):
    from qgis.PyQt.QtGui import QColor
    renderer = layer.renderer()
    _keep_renderer(qtools, layer, undo)
    pal = R.OKABE_ITO_FILL if _geom(layer) == "poligono" else R.OKABE_ITO
    k = 0
    for i, cat in enumerate(renderer.categories()):
        if cat.symbol() is None or str(cat.value()) in ("", "NULL"):
            continue
        sym = cat.symbol().clone()
        sym.setColor(QColor(pal[k % len(pal)]))
        renderer.updateCategorySymbol(i, sym)
        k += 1
    _refresh(qtools, layer)
    return True


def _round_labels(qtools, layer, undo):
    renderer = layer.renderer()
    values = [abs(v) for r in renderer.ranges() for v in (r.lowerValue(), r.upperValue())]
    span = (max(values) - min(values)) if values else 0
    precision = 0 if span >= 50 else 1 if span >= 5 else 2
    try:
        _keep_renderer(qtools, layer, undo)
        method = renderer.classificationMethod()
        method.setLabelPrecision(precision)
        method.setLabelTrimTrailingZeroes(True)
        renderer.updateRangeLabels()
    except AttributeError:
        try:
            fmt = renderer.labelFormat()
            fmt.setPrecision(precision)
            fmt.setTrimTrailingZeroes(True)
            renderer.setLabelFormat(fmt, True)
        except Exception:  # noqa: BLE001
            return False
    _refresh(qtools, layer)
    return True


def _sequential_ramp(qtools, layer, undo):
    try:
        from qgis.core import QgsColorBrewerColorRamp
        renderer = layer.renderer()
        n = max(3, min(9, len(renderer.ranges())))
        _keep_renderer(qtools, layer, undo)
        renderer.updateColorRamp(QgsColorBrewerColorRamp("YlGnBu", n))
    except Exception:  # noqa: BLE001
        return False
    _refresh(qtools, layer)
    return True


def _check_labels(qtools, layers, fix, issues, undo):
    """Etiquetas encimadas o que no caben, según el último dibujo del lienzo."""
    try:
        results = qtools.active_canvas().labelingResults()
    except Exception:  # noqa: BLE001
        results = None
    if results is None:
        return
    try:
        labels = results.allLabels()
    except Exception:  # noqa: BLE001
        return
    ids = {l.id(): l for l in layers}
    by_layer = {}
    unplaced = {}
    for p in labels:
        lid = getattr(p, "layerID", None)
        if lid not in ids:
            continue
        if getattr(p, "isUnplaced", False):
            unplaced[lid] = unplaced.get(lid, 0) + 1
            continue
        r = p.labelRect
        sx, sy = r.width() * 0.04, r.height() * 0.04        # rozar no cuenta como encimar
        by_layer.setdefault(lid, []).append((r.xMinimum() + sx, r.yMinimum() + sy, r.xMaximum() - sx,
                                             r.yMaximum() - sy))
    for lid, rects in by_layer.items():
        pairs = R.overlapping_pairs(rects)
        if not pairs:
            continue
        layer = ids[lid]
        done = fix and _prevent_overlap(qtools, layer, undo)
        issues.append(R.issue("etiquetas", "En «%s» hay %d par(es) de etiquetas encimadas." % (layer.name(), pairs) +
                              (" Ya no se enciman: QGIS omite las que no caben." if done else ""),
                              None if done else "Propiedades › Etiquetas › Ubicación › Superposición: «Nunca "
                              "superponer», o etiqueta menos elementos.", fixed=done, auto=True))
    for lid, n in unplaced.items():
        placed = len(by_layer.get(lid, []))
        if n >= 10 and n > 0.25 * (n + placed):
            issues.append(R.issue("etiquetas", "En «%s» %d de %d etiquetas no caben en esta escala y QGIS no las "
                                  "dibuja." % (ids[lid].name(), n, n + placed),
                                  "Acerca el mapa, usa una letra más chica o etiqueta sólo lo importante."))


def _prevent_overlap(qtools, layer, undo):
    try:
        from qgis.core import Qgis, QgsVectorLayerSimpleLabeling
        labeling = layer.labeling()
        if labeling is None or not hasattr(labeling, "settings"):
            return False
        prev = labeling.clone()
        s = labeling.settings()
        s.placementSettings().setOverlapHandling(Qgis.LabelOverlapHandling.PreventOverlap)
        try:
            s.placementSettings().setAllowDegradedPlacement(False)
        except AttributeError:
            pass
        layer.setLabeling(QgsVectorLayerSimpleLabeling(s))

        def restore(layer=layer, prev=prev):
            layer.setLabeling(prev.clone())
            layer.triggerRepaint()
        undo.append(restore)
        layer.triggerRepaint()
        return True
    except Exception:  # noqa: BLE001
        return False


def _check_crs(crs, has_scalebar, issues):
    if not crs.isValid():
        issues.append(R.issue("src", "El mapa no tiene SRC definido.", "Proyecto › Propiedades › SRC.",
                              level="falta"))
        return
    auth = crs.authid()
    if crs.isGeographic():
        issues.append(R.issue("src", "El mapa está en grados (%s): la escala y las distancias no son reales%s." % (
            auth, " y la barra de escala mide mal" if has_scalebar else ""),
            "Usa un SRC proyectado: EPSG:6372 (México, Lambert) o la zona UTM del área; dime «cambia el SRC del "
            "proyecto a EPSG:6372»."))
    elif auth in ("EPSG:3857", "EPSG:900913"):
        issues.append(R.issue("src", "El mapa está en Web Mercator (EPSG:3857): deforma las áreas y la escala "
                              "cambia con la latitud.", "Para un mapa impreso usa EPSG:6372 (México) o UTM."))


def _check_layout(qtools, lay, layers, fix, issues, checked, undo_from):
    items = _layout_items(lay)
    kinds = [k for _i, k in items]
    labels = [i for i, k in items if k == "label"]
    texts = [i.text() for i in labels]
    page = lay.pageCollection().pages()[0] if lay.pageCollection().pages() else None
    name = lay.name()
    run = qtools.registry.execute

    def add(tool, args):
        try:
            run(tool, dict(args, layout=name))
            return True
        except Exception:  # noqa: BLE001
            return False

    if "map" not in kinds:
        done = fix and add("add_layout_map", {})
        issues.append(R.issue("mapa", "El layout no tiene mapa." + (" Agregué el mapa con la vista actual." if done
                                                                    else ""),
                              None if done else "Añadir elemento › Añadir mapa.", fixed=done, level="falta",
                              auto=True))
    titles = [i for i in labels if not R.is_source_text(i.text()) and not R.has_scale_text(i.text()) and
              (_font_size(i) >= 14 or any(w in (i.id() or "").lower() for w in ("titul", "títul", "title", "titre")))]
    if titles:
        checked.append("título")
    else:
        lang = _lang()
        text = R.title_for(name, [l.name() for l in layers], lang)
        done = fix and add("add_layout_label", {"text": text, "font_size": 20, "bold": True, "item_id": "Título",
                                                "position": "arriba-centro"})
        issues.append(R.issue("titulo", ("Le faltaba el título: puse «%s» (cámbialo con «cambia el título a …»)."
                                         % text) if done else "Falta el título.",
                              None if done else "Añadir elemento › Añadir etiqueta, con letra grande arriba; o dime "
                              "«corrige mi mapa».", fixed=done, level="falta", auto=True))
    has_bar = "scalebar" in kinds
    if has_bar or any(R.has_scale_text(t) for t in texts):
        checked.append("escala")
    else:
        done = fix and add("add_layout_scalebar", {"units": "km", "position": "abajo-derecha"})
        issues.append(R.issue("escala", "Le faltaba la escala: agregué una barra de escala en km." if done else
                              "Falta la escala.", None if done else "Añadir elemento › Añadir barra de escala.",
                              fixed=done, level="falta", auto=True))
    if any(_is_north(i, k) for i, k in items):
        checked.append("norte")
    else:
        done = fix and add("add_layout_north_arrow", {"position": "arriba-derecha"})
        issues.append(R.issue("norte", "Le faltaba el norte: agregué la flecha." if done else "Falta la flecha de "
                              "norte.", None if done else "Añadir elemento › Añadir flecha de norte.", fixed=done,
                              level="falta", auto=True))
    legends = [i for i, k in items if k == "legend"]
    if legends:
        checked.append("leyenda")
    else:
        done = fix and add("add_layout_legend", {"title": "Simbología", "position": "abajo-izquierda"})
        issues.append(R.issue("leyenda", "Le faltaba la leyenda: agregué una con las capas visibles." if done else
                              "Falta la leyenda.", None if done else "Añadir elemento › Añadir leyenda.", fixed=done,
                              level="falta", auto=True))
    if any(R.is_source_text(t) for t in texts):
        checked.append("fuente")
    else:
        from ..core import settings
        try:
            folder = settings.download_dir()
        except Exception:  # noqa: BLE001
            folder = None
        info = [{"name": l.name(), "source": l.source(), "provider": l.providerType()} for l in layers]
        credit = R.source_text(info, folder, _lang())
        known = bool(R.guess_sources(info, folder))
        done = fix and add("add_layout_label", {"text": credit, "font_size": 8, "bold": False, "item_id": "Fuente",
                                                "position": "abajo-centro"})
        if done:
            text = ("Le faltaba la fuente: puse «%s»." if known else
                    "Le faltaba la fuente: puse «%s». Complétala.") % credit
        else:
            text = "Falta la fuente de los datos."
        issues.append(R.issue("fuente", text, None if done else "Añadir elemento › Añadir etiqueta con «Fuente: …» "
                              "abajo.", fixed=done, level="falta", auto=True))
    for i in labels:
        if R.is_placeholder(i.text()):
            issues.append(R.issue("texto", "El texto «%s» parece de relleno." % i.text().strip()[:40],
                                  "Selecciónalo y escribe el texto real (o dime «cambia el título a …»)."))
    _check_clipped(labels, fix, issues, undo_from)
    _check_empty_pages(lay, issues)
    # Las leyendas y etiquetas sobre el mapa son normales. Compara sólo adornos entre sí.
    visible = [(i, k, i.sceneBoundingRect()) for i, k in items
               if k in ("label", "legend", "scalebar", "north") and i.isVisible()][:150]
    collisions = []
    for pos, (a, first, ra) in enumerate(visible):
        for b, second, rb in visible[pos+1:]:
            if a.page() != b.page() or not ra.intersects(rb):
                continue
            common = ra.intersected(rb)
            size = min(ra.width()*ra.height(), rb.width()*rb.height())
            if size > 0 and common.width()*common.height() / size >= .25:
                collisions.append("%s / %s" % (a.id() or first, b.id() or second))
    if collisions:
        issues.append(R.issue("posición", "Posibles superposiciones en el diseño: " + ", ".join(collisions[:5]),
                              "Comprueba los recuadros antes de exportar."))
    if page is not None:
        pw, ph = page.pageSize().width(), page.pageSize().height()
        for i, k in items:
            try:
                p = i.pagePositionWithUnits()
            except AttributeError:
                p = i.positionWithUnits()
            z = i.sizeWithUnits()
            if p.x() < -0.5 or p.y() < -0.5 or p.x() + z.width() > pw + 0.5 or p.y() + z.height() > ph + 0.5:
                label = i.id() or {"map": "mapa", "legend": "leyenda", "scalebar": "escala", "north": "norte",
                                   "label": "texto"}.get(k, k)
                done = fix and _fit_page(qtools, lay, i, k, pw, ph, undo_from)
                issues.append(R.issue("pagina", ("«%s» se salía de la hoja: lo acomodé dentro." if done else
                                                 "«%s» se sale de la hoja.") % label,
                                      None if done else "Muévelo o hazlo más chico para que quede dentro de la página.",
                                      fixed=done, auto=True))
    # nombres de archivo o de campo en la leyenda
    for legend in [i for i, k in _layout_items(lay) if k == "legend"]:
        _check_legend_names(qtools, legend, fix, issues, undo_from)
    return has_bar or "scalebar" in [k for _i, k in _layout_items(lay)]


def _check_clipped(labels, fix, issues, undo):
    """Textos que no caben en su recuadro: al imprimir salen cortados."""
    from qgis.core import QgsLayoutSize
    for label in labels:
        text = label.currentText().strip()
        if not text:
            continue
        need, has = label.sizeForText(), label.sizeWithUnits()
        html = getattr(label.mode(), "value", label.mode())
        lines = max(1.0, need.width() / max(has.width(), 0.1))          # el texto que no cabe a lo ancho baja de renglón
        height = need.height() if lines <= 1.02 else need.height() * (int(lines) + 1)
        if int(html) == 1 or has.height() + 0.4 >= height:
            continue
        done = False
        if fix and height <= 60:
            old = label.sizeWithUnits()
            label.attemptResize(QgsLayoutSize(has.width(), height + 0.6))
            undo.append(lambda label=label, old=old: label.attemptResize(old))
            done = True
        short = text.split("\n")[0][:40]
        issues.append(R.issue("texto", ("El texto «%s» salía recortado: agrandé su recuadro." if done else
                                        "El texto «%s» no cabe en su recuadro y sale recortado.") % short,
                              None if done else "Agranda el recuadro o usa una letra más chica.", fixed=done, auto=True))


def _check_empty_pages(lay, issues):
    """Hojas sin ningún elemento: salen en blanco en el PDF."""
    pages = lay.pageCollection()
    if pages.pageCount() < 2:
        return
    for i in range(pages.pageCount()):
        if not any(k != "page" and item.page() == i for item, k in _layout_items(lay)):
            issues.append(R.issue("pagina", "La página %d del layout está vacía." % (i + 1),
                                  "Bórrala: clic derecho sobre la página › Eliminar página."))


def _fit_page(qtools, lay, item, kind, pw, ph, undo):
    """Mete un elemento en la hoja: el mapa se encoge a la hoja menos 10 mm de margen (conservando lo que muestra);
    lo demás se recorre hacia adentro."""
    from qgis.core import QgsLayoutPoint, QgsLayoutSize
    from .layout_tools import _mm
    try:
        p = item.pagePositionWithUnits()
    except AttributeError:
        p = item.positionWithUnits()
    z = item.sizeWithUnits()
    old_pos, old_size = item.positionWithUnits(), item.sizeWithUnits()
    m = 10.0
    w, h = min(z.width(), pw - 2 * m), min(z.height(), ph - 2 * m)
    x = min(max(p.x(), m if kind == "map" else 0.0), pw - w - (m if kind == "map" else 0.0))
    y = min(max(p.y(), m if kind == "map" else 0.0), ph - h - (m if kind == "map" else 0.0))
    try:
        extent = item.extent() if kind == "map" else None
        page = item.page() if hasattr(item, "page") else 0
        item.attemptMove(QgsLayoutPoint(x, y, _mm()), page=max(0, page))
        item.attemptResize(QgsLayoutSize(w, h, _mm()))
        if extent is not None:
            item.zoomToExtent(extent)

        def restore(item=item, old_pos=old_pos, old_size=old_size, extent=extent):
            item.attemptResize(old_size)
            item.attemptMove(old_pos)
            if extent is not None:
                item.zoomToExtent(extent)
        undo.append(restore)
        return True
    except Exception:  # noqa: BLE001
        return False


def _check_legend_names(qtools, legend, fix, issues, undo):
    nodes = legend.model().rootGroup().findLayers()
    bad = [(n, n.name()) for n in nodes if n.layer() is not None and R.looks_like_field(n.name())]
    if not bad:
        return
    shown = ", ".join("«%s»" % b for _n, b in bad[:4])
    done = False
    if fix:
        auto = legend.autoUpdateModel()
        if auto:
            legend.setAutoUpdateModel(False)     # la leyenda deja de copiar el panel: así el nombre no cambia la capa
        nodes = legend.model().rootGroup().findLayers()
        changed = []
        for n in nodes:
            if n.layer() is not None and R.looks_like_field(n.name()):
                old, used = n.name(), n.useLayerName()
                n.setUseLayerName(False)
                n.setName(R.pretty_name(old))
                changed.append((n, old, used))
        legend.updateLegend()

        def restore(legend=legend, changed=changed, auto=auto):
            for n, old, used in changed:
                n.setName(old)
                n.setUseLayerName(used)
            if auto:
                legend.setAutoUpdateModel(True)
            legend.updateLegend()
        undo.append(restore)
        done = bool(changed)
    issues.append(R.issue("nombres", "La leyenda muestra nombres de archivo o de campo: %s." % shown +
                          (" Los cambié por texto («%s»)." % R.pretty_name(bad[0][1]) if done else ""),
                          None if done else "En la leyenda: doble clic en cada capa y escribe un nombre claro.",
                          fixed=done, auto=True))


def _lang():
    from ..core import i18n, teach
    return teach.LANG[0] or i18n.lang()


def _review(qtools, layout=None, fix=False, scope="todo"):
    from ..core.i18n import tr, translate_text
    lang = _lang()
    lay, note = _pick_layout(layout)
    note = translate_text(note, lang) if note else note
    created = ""
    issues, checked, undo = [], [], []
    start = len(qtools._undo)
    project = QgsProject.instance()
    if lay is None and fix and scope != "colores":
        from .layout_tools import _manager
        layers = _map_layers(qtools, None)
        name = R.title_for("", [l.name() for l in layers], lang)
        qtools.registry.execute("create_layout", {"name": name})
        lay = _manager().printLayouts()[-1]
        created = tr("No había layout: creé «%s» con el mapa actual.", lang) % lay.name() + " "
    layers = _map_layers(qtools, lay)
    has_bar = False
    if lay is not None and scope != "colores":
        has_bar = _check_layout(qtools, lay, layers, fix, issues, checked, undo)
    elif lay is None:
        issues.append(R.issue("mapa", "No hay layout: el título, la escala, el norte, la leyenda y la fuente se "
                              "revisan en el layout.", "Dime «corrige mi mapa» y armo uno con todo.", level="falta",
                              auto=True))
    if scope != "layout":
        crs = project.crs()
        if lay is not None:
            from qgis.core import QgsLayoutItemMap
            maps = [i for i in lay.items() if isinstance(i, QgsLayoutItemMap)]
            if maps:
                crs = maps[0].crs()
        _check_crs(crs, has_bar, issues)
        if not any(i["tema"] == "src" for i in issues):
            checked.append("SRC")
        _check_colors(qtools, layers, fix, issues, undo)
        _check_labels(qtools, layers, fix, issues, undo)
    # todo lo corregido en un solo «deshacer»
    if fix:
        inner = qtools._undo[start:]
        del qtools._undo[start:]
        steps = [r for _d, r in inner] + undo
        if steps:
            def restore_all(steps=steps):
                for fn in reversed(steps):
                    try:
                        fn()
                    except Exception:  # noqa: BLE001
                        pass
            qtools._push_undo("correcciones del revisor cartográfico", restore_all)
        if lay is not None:
            lay.refresh()
    msg = created + R.report(issues, lay.name() if lay is not None else None, fixing=fix, checked=checked,
                             lang=lang) + ((" " + note) if note else "")
    return {"message": msg, "issues": issues, "layout": lay.name() if lay is not None else None,
            "fixed": sum(1 for i in issues if i["corregido"])}


def _field_layer(layer, project):
    import os
    import sqlite3
    from pathlib import Path
    from qgis.core import QgsVectorLayer, QgsProviderRegistry
    row = dict(name=layer.name(), valid=layer.isValid(), crs=layer.crs().authid())
    if not row["valid"]:
        return row
    provider = layer.providerType()
    row["online"] = provider.lower() in ("wms", "wfs", "postgres", "arcgisfeatureserver", "arcgismapserver", "wcs")
    if provider in ("ogr", "gdal", "spatialite"):
        uri = QgsProviderRegistry.instance().decodeUri(provider, layer.source())
        path = uri.get("path") or layer.source().split("|")[0]
        if path.startswith(("/vsicurl", "http:", "https:")):
            row["online"] = True
        elif path and os.path.isfile(path):
            row.update(file=os.path.normcase(os.path.realpath(path)), size=os.path.getsize(path),
                       absolute=os.path.isabs(project.writePath(path)))
            if path.lower().endswith(".gpkg"):
                try:
                    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=0.2)
                    try:
                        row["multi"] = bool(db.execute("SELECT 1 FROM gpkg_contents LIMIT 1 OFFSET 1").fetchone())
                    finally:
                        db.close()
                except sqlite3.Error:
                    row["valid"] = False
    if isinstance(layer, QgsVectorLayer):
        form = layer.editFormConfig()
        layout = form.layout()
        automatic = int(getattr(layout, "value", layout)) == 0
        custom = any(layer.editorWidgetSetup(i).type() not in ("", "TextEdit", "Range")
                     for i in range(len(layer.fields())))
        row.update(vector=True, form=not automatic or custom,
                   editable=bool(row.get("file") and layer.supportsEditing() and not layer.readOnly()))
    return row


def register(qtools):
    reg = qtools.registry
    from . import field_package
    field_package.register(qtools)
    common = [Param("layout", "string", "nombre del layout (por defecto el único o el último)", required=False)]

    @reg.tool("review_field_project", "Revisa capas, formularios, rutas y tamaño para salir a campo con QField.",
              [], risk=RISK_READ)
    def review_field_project():
        from qgis.core import QgsProject
        from ..core.field_review import review
        project = QgsProject.instance()
        rows = [_field_layer(layer, project) for layer in own_layers(project)]
        return review(rows, project.crs().authid(), _lang())

    @reg.tool("review_map",
              "Revisor cartográfico: revisa el mapa como un profesor de cartografía. En el layout: título, escala, "
              "norte, leyenda, fuente, textos de relleno y elementos fuera de la hoja; en el mapa: SRC apto para "
              "medir, colores que se confunden (también con daltonismo), rampas arcoíris, etiquetas encimadas y "
              "leyenda con nombres de archivo/campo, códigos o muchos decimales. Sólo revisa; para corregir usa "
              "fix_map.", common, risk=RISK_READ)
    def review_map(layout=None):
        return _review(qtools, layout, fix=False)

    @reg.tool("fix_map",
              "Corrige el mapa con lo que encuentra el revisor cartográfico: agrega título, escala, norte, leyenda y "
              "fuente que falten (crea un layout si no hay), pone colores aptos para daltonismo, evita etiquetas "
              "encimadas y limpia nombres y decimales de la leyenda. Todo se deshace en un paso.",
              common + [Param("scope", "string", "todo | layout (sólo los elementos del layout) | colores (sólo "
                              "colores, etiquetas y leyenda de las capas)", required=False, default="todo")],
              risk=RISK_EDIT)
    def fix_map(layout=None, scope="todo"):
        scope = (scope or "todo").lower()
        if scope not in ("todo", "layout", "colores"):
            scope = "todo"
        return _review(qtools, layout, fix=True, scope=scope)
