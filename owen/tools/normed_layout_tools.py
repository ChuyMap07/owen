"""Plantilla de mapa con norma (A2): un layout completo «tipo INEGI» en un solo paso.

Marco exterior, mapa con cuadrícula UTM (metros) y coordenadas geográficas en el borde, y bloque marginal con título,
mapa de ubicación (país o región alrededor, con el área del mapa en rojo), simbología, escala gráfica y numérica,
norte y créditos (proyección, datum, fuente tomada de los datos, autor y fecha). Las medidas y los textos se calculan
en `core/norma.py` (puro); aquí sólo se crean los elementos de QGIS. Todo se deshace en un paso.
"""

import os

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFillSymbol,
    QgsLayoutItemLabel,
    QgsLayoutItemLegend,
    QgsLayoutItemMap,
    QgsLayoutItemMapGrid,
    QgsLayoutItemScaleBar,
    QgsLayoutItemShape,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsPrintLayout,
    QgsProject,
    QgsRectangle,
)
from qgis.PyQt.QtCore import Qt

from ..core import norma
from ..core.paper import oriented, parse_orientation, parse_paper, PAPER_SIZES
from .layout_tools import _LAST_CREATED, _fit_legend, _manager, _mm, layout_names
from .registry import RISK_EDIT, Param, ToolError

INSET_TAG = "owen_ubicacion"
INK = "#1B2A30"


def _lang():
    try:
        from ..core import i18n, teach
        return teach.LANG[0] or i18n.lang()
    except Exception:  # noqa: BLE001
        return "es"


def _enum(cls, group, name):
    value = getattr(cls, name, None)
    return value if value is not None else getattr(getattr(cls, group), name)


def _place(item, rect):
    x, y, w, h = rect
    item.attemptMove(QgsLayoutPoint(float(x), float(y), _mm()))
    item.attemptResize(QgsLayoutSize(float(w), float(h), _mm()))


def _label(lay, text, rect, size, bold=False, align="center", item_id=None, valign_top=True):
    from .map_design_tools import text_format
    label = QgsLayoutItemLabel(lay)
    label.setText(text)
    label.setTextFormat(text_format(size, INK, "DemiBold" if bold else "Normal"))
    h = {"center": "AlignHCenter", "left": "AlignLeft"}[align]
    v = "AlignTop" if valign_top else "AlignVCenter"
    label.setHAlign(getattr(Qt, h, None) or getattr(Qt.AlignmentFlag, h))
    label.setVAlign(getattr(Qt, v, None) or getattr(Qt.AlignmentFlag, v))
    _place(label, rect)
    if item_id:
        label.setId(item_id)
    lay.addLayoutItem(label)
    return label


def _rect_shape(lay, rect, width=0.5, item_id=None):
    shape = QgsLayoutItemShape(lay)
    enum = getattr(QgsLayoutItemShape, "Shape", QgsLayoutItemShape)
    shape.setShapeType(enum.Rectangle)
    shape.setSymbol(QgsFillSymbol.createSimple({"color": "0,0,0,0", "style": "no", "outline_color": "27,42,48,255",
                                                "outline_width": "%g" % width, "outline_width_unit": "MM"}))
    _place(shape, rect)
    if item_id:
        shape.setId(item_id)
    lay.addLayoutItem(shape)
    return shape


def _to_tuple(r):
    return (r.xMinimum(), r.yMinimum(), r.xMaximum(), r.yMaximum())


def _datum(crs):
    try:
        ens = crs.datumEnsemble()
        if ens.isValid() and ens.name():
            return ens.name().replace(" ensemble", "")
    except AttributeError:
        pass
    proj = crs.toProj() if hasattr(crs, "toProj") else crs.toProj4()
    for key in ("+datum=", "+ellps="):
        if key in proj:
            return proj.split(key, 1)[1].split()[0]
    try:
        return crs.ellipsoidAcronym() or None
    except AttributeError:
        return None


def _world_layers(qtools, lang):
    """Capas del mapa del mundo de QGIS para el mapa de ubicación (fuera del panel de capas)."""
    from qgis.core import QgsApplication, QgsVectorLayer
    gpkg = os.path.join(QgsApplication.pkgDataPath(), "resources", "data", "world_map.gpkg")
    if not os.path.exists(gpkg):
        return []
    out = []
    for table, name, style in (
            ("states_provinces", "Ubicación - estados", {"color": "236,236,236,255", "outline_color": "160,160,160,255",
                                                          "outline_width": "0.1", "outline_width_unit": "MM"}),
            ("countries", "Ubicación - países", {"color": "0,0,0,0", "style": "no", "outline_color": "70,70,70,255",
                                                  "outline_width": "0.25", "outline_width_unit": "MM"})):
        lyr = QgsVectorLayer("%s|layername=%s" % (gpkg, table), name, "ogr")
        if not lyr.isValid():
            continue
        lyr.renderer().setSymbol(QgsFillSymbol.createSimple(style))
        lyr.setCustomProperty(INSET_TAG, True)
        QgsProject.instance().addMapLayer(lyr, False)     # no aparece en el panel de capas ni en la leyenda
        out.append(lyr)
    return out


def _country_extent(world, center_wgs):
    """Rectángulo (en grados) del país que contiene el centro del mapa."""
    from qgis.core import QgsFeatureRequest, QgsGeometry, QgsPointXY
    countries = [l for l in world if "países" in l.name()]
    if not countries:
        return None
    lyr = countries[0]
    pt = QgsGeometry.fromPointXY(QgsPointXY(center_wgs.x(), center_wgs.y()))
    req = QgsFeatureRequest().setFilterRect(QgsRectangle(center_wgs.x() - 0.01, center_wgs.y() - 0.01,
                                                         center_wgs.x() + 0.01, center_wgs.y() + 0.01))
    for f in lyr.getFeatures(req):
        g = f.geometry()
        if g and g.contains(pt):
            # partes lejanas (islas, territorios de ultramar) no cuentan: sólo la parte que contiene el punto
            for part in g.asGeometryCollection() or [g]:
                if part.contains(pt):
                    return part.boundingBox()
            return g.boundingBox()
    return None


def globe_view(main, country):
    """(SRC, extensión) del mapa de ubicación: el país si el mapa es una parte de él; si el mapa ya abarca el país, el
    continente alrededor, en una proyección centrada ahí (en la del proyecto el mundo se deforma)."""
    x0, y0, x1, y1 = main
    lon, lat = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    project = QgsProject.instance()
    wgs = QgsCoordinateReferenceSystem("EPSG:4326")
    inside = country is not None and ((country[2] - country[0]) > (x1 - x0) * 1.5 or
                                      (country[3] - country[1]) > (y1 - y0) * 1.5)
    if inside:
        lon, lat = (country[0] + country[2]) / 2.0, (country[1] + country[3]) / 2.0
    crs = QgsCoordinateReferenceSystem.fromProj(
        "+proj=laea +lat_0=%.3f +lon_0=%.3f +datum=WGS84 +units=m +no_defs" % (lat, lon))
    if inside:
        ext = QgsCoordinateTransform(wgs, crs, project).transformBoundingBox(QgsRectangle(*country))
        ext.scale(1.1)
        return crs, ext
    side = max(min(max(x1 - x0, y1 - y0) * 111000.0 * 1.3, 6000000.0), 300000.0)
    return crs, QgsRectangle(-side, -side, side, side)


def legend_components():
    """(título, grupo, subgrupo, elemento) de la leyenda, con el nombre que tengan en esta versión de QGIS."""
    try:
        from qgis.core import Qgis
        c = Qgis.LegendComponent
    except (ImportError, AttributeError):
        from qgis.core import QgsLegendStyle as c
    return c.Title, c.Group, c.Subgroup, c.SymbolLabel


def register(qtools):
    from . import map_pair
    map_pair.register(qtools)
    from . import map_design_tools
    map_design_tools.register(qtools)
    from . import layout_edit_tools
    layout_edit_tools.register(qtools)
    reg = qtools.registry
    sizes = ", ".join(PAPER_SIZES)

    @reg.tool("create_normed_layout",
              "Layout con norma cartográfica (tipo INEGI) en un paso: marco, mapa con cuadrícula UTM y coordenadas "
              "geográficas en el borde, y bloque marginal con título, mapa de ubicación, simbología, escala gráfica y "
              "numérica (redondeada, p. ej. 1:50 000), norte y créditos (proyección, datum, fuente tomada de los "
              "datos, autor y fecha). Tamaños: %s." % sizes,
              [Param("title", "string", "título del mapa (si no, el del proyecto o la capa principal)", required=False),
               Param("layer", "string", "capa cuya extensión se muestra (si no, la vista actual)", required=False),
               Param("size", "string", "tamaño de hoja", required=False, default="carta"),
               Param("orientation", "string", "vertical | horizontal (si no, según la forma del área)",
                     required=False),
               Param("scale", "number", "escala, p. ej. 50000 (si no, la escala redonda en que cabe el área)",
                     required=False),
               Param("author", "string", "quién lo elaboró (sale en los créditos)", required=False),
               Param("source", "string", "fuente de los datos (si no, se deduce de las capas)", required=False),
               Param("subtitle", "string", "subtítulo (p. ej. el municipio o la práctica)", required=False),
               Param("inset", "boolean", "incluir el mapa de ubicación", required=False, default=True)],
              risk=RISK_EDIT, aliases={"titulo": "title", "capa": "layer", "area": "layer", "extent_layer": "layer",
                                       "escala": "scale", "autor": "author", "fuente": "source", "name": "title",
                                       "subtitulo": "subtitle", "paper": "size", "tamano": "size"})
    def create_normed_layout(title=None, layer=None, size="carta", orientation=None, scale=None, author=None,
                             source=None, subtitle=None, inset=True):
        from ..core import map_review as R
        from .map_design_tools import north_arrow, number_labels
        lang = _lang()
        t = norma.texts(lang)
        project = QgsProject.instance()
        canvas = qtools.active_canvas()
        pcrs = project.crs()
        # ---- extensión a mostrar (en el SRC del proyecto)
        main_layer = None
        if layer:
            main_layer = qtools.resolve_layer(layer)
            xf = QgsCoordinateTransform(main_layer.crs(), pcrs, project)
            extent = xf.transformBoundingBox(main_layer.extent())
        else:
            extent = canvas.extent()
        if extent.isEmpty() or not extent.isFinite():
            raise ToolError("No hay nada que mostrar: carga una capa o acerca la vista al área del mapa.")
        # ---- SRC del mapa: el del proyecto, salvo grados o Web Mercator (no sirven para medir) → UTM de la zona
        wgs = QgsCoordinateReferenceSystem("EPSG:4326")
        center_wgs = QgsCoordinateTransform(pcrs, wgs, project).transform(extent.center())
        zone, hemi, utm_epsg = norma.utm_zone(center_wgs.x(), center_wgs.y())
        utm = QgsCoordinateReferenceSystem("EPSG:%d" % utm_epsg)
        map_crs = pcrs
        if pcrs.isGeographic() or pcrs.authid() in ("EPSG:3857", "EPSG:900913"):
            map_crs = utm
        map_extent = QgsCoordinateTransform(pcrs, map_crs, project).transformBoundingBox(extent)
        # ---- hoja
        parsed = parse_paper(size or "carta")
        if not parsed:
            raise ToolError("No conozco el tamaño '%s'. Usa: %s." % (size, sizes))
        orient = parse_orientation(orientation or "") or norma.auto_orientation(map_extent.width(),
                                                                                map_extent.height())
        pw, ph = oriented(parsed[1], orient)
        b = norma.blocks(pw, ph)
        # ---- título
        visible = [n.layer() for n in project.layerTreeRoot().findLayers()
                   if n.isVisible() and n.layer() is not None and not n.layer().customProperty(INSET_TAG)]
        title = (title or "").strip() or project.title() or R.title_for("", [l.name() for l in visible], lang)
        name = title
        if name in layout_names():
            i = 2
            while "%s %d" % (title, i) in layout_names():
                i += 1
            name = "%s %d" % (title, i)
        lay = QgsPrintLayout(project)
        lay.initializeDefaults()
        lay.setName(name)
        lay.pageCollection().pages()[0].setPageSize(QgsLayoutSize(pw, ph, _mm()))
        added_layers = []
        try:
            # ---- mapa principal
            mp = QgsLayoutItemMap(lay)
            mp.setId("Mapa")
            lay.addLayoutItem(mp)
            _place(mp, b["map"])
            mp.setCrs(map_crs)
            # En 3.28 el mapa nuevo puede tener una extensión inicial vacía.
            mp.setExtent(map_extent)
            _place(mp, b["map"])
            mp.zoomToExtent(map_extent)
            wanted = float(scale) if scale else norma.nice_scale(mp.scale())
            if wanted:
                mp.setScale(float(wanted))
            if main_layer is not None or visible:
                mp.setLayers(visible)
                mp.setKeepLayerSet(True)
            number_labels(mp, visible, lang)
            mp.setFrameEnabled(True)
            # ---- cuadrículas: UTM en metros (líneas, coordenadas dentro del marco) y geográfica en el borde
            ext_utm = QgsCoordinateTransform(map_crs, utm, project).transformBoundingBox(mp.extent())
            step_m = norma.grid_interval_m(min(ext_utm.width(), ext_utm.height()), 4)
            _add_grids(mp, utm, step_m, lang)
            # ---- marco exterior y bloque marginal
            _rect_shape(lay, b["neatline"], 0.7, "Marco")
            px, py, pwid, phei = b["panel"]
            _rect_shape(lay, (px - 2.0, py - 1.0, pwid + 4.0, phei + 2.0), 0.3, "Bloque marginal")
            # ---- título
            tx, ty, tw, th = b["title"]
            _label(lay, title, (tx, ty, tw, th * (0.62 if subtitle else 1.0)), 15 if len(title) < 40 else 12,
                   bold=True, item_id="Título")
            if subtitle:
                _label(lay, subtitle, (tx, ty + th * 0.62, tw, th * 0.38), 9, item_id="Subtítulo")
            # ---- mapa de ubicación
            if inset:
                world = _world_layers(qtools, lang)
                added_layers.extend(world)
                if world:
                    ix, iy, iw, ih = b["inset"]
                    _label(lay, t["location"], (ix, iy, iw, 4.5), 8, bold=True, item_id="Localización (título)")
                    ins = QgsLayoutItemMap(lay)
                    ins.setId("Localización")
                    _place(ins, (ix, iy + 5.0, iw, ih - 5.0))
                    ins.setLayers(world)
                    ins.setKeepLayerSet(True)
                    ctx = _country_extent(world, center_wgs)
                    main_wgs = QgsCoordinateTransform(map_crs, wgs, project).transformBoundingBox(mp.extent())
                    ins_crs, ins_ext = globe_view(_to_tuple(main_wgs), _to_tuple(ctx) if ctx is not None else None)
                    ins.setCrs(ins_crs)
                    ins.zoomToExtent(ins_ext)
                    ins.setFrameEnabled(True)
                    lay.addLayoutItem(ins)
                    ov = ins.overview()
                    ov.setLinkedMap(mp)
                    ov.setFrameSymbol(QgsFillSymbol.createSimple({
                        "color": "220,30,30,90", "outline_color": "200,0,0,255", "outline_width": "0.5",
                        "outline_width_unit": "MM"}))
            # ---- simbología
            lx, ly, lw, lh = b["legend"]
            legend = QgsLayoutItemLegend(lay)
            legend.setId("Simbología")
            legend.setTitle(t["legend"])
            legend.setLinkedMap(mp)
            legend.setAutoUpdateModel(False)
            root = legend.model().rootGroup()
            root.removeAllChildren()
            for lyr in visible:
                root.addLayer(lyr)
            if len(visible) > 6 and b["side"] == "right":
                legend.setColumnCount(2)
            _legend_fonts(legend)
            legend.model().setLayerStyleOverrides(mp.layerStyleOverrides())
            lay.addLayoutItem(legend)
            legend.setLegendFilterByMapEnabled(True)
            _fit_legend(lay, legend)
            size_now = legend.sizeWithUnits()
            legend.setResizeToContents(False)
            _place(legend, (lx, ly, lw, min(lh, max(size_now.height(), 10.0))))
            # ---- escala gráfica y numérica
            sx, sy, sw, sh = b["scale"]
            ground = sw * 0.85 / 1000.0 * mp.scale()
            seg = norma.bar_segment(ground, 2)
            km = seg >= 1000
            bar = QgsLayoutItemScaleBar(lay)
            bar.setId("Escala gráfica")
            bar.setStyle("Single Box")
            bar.setLinkedMap(mp)
            try:
                from qgis.core import Qgis
                bar.setUnits(Qgis.DistanceUnit.Kilometers if km else Qgis.DistanceUnit.Meters)
            except (ImportError, AttributeError):
                from qgis.core import QgsUnitTypes
                bar.setUnits(QgsUnitTypes.DistanceKilometers if km else QgsUnitTypes.DistanceMeters)
            bar.setUnitLabel(" km" if km else " m")
            bar.setNumberOfSegmentsLeft(0)
            bar.setNumberOfSegments(2)
            bar.setUnitsPerSegment(seg / 1000.0 if km else seg)
            try:
                bar.setSegmentSizeMode(_enum(QgsLayoutItemScaleBar, "SegmentSizeMode", "SegmentSizeFixed"))
            except AttributeError:
                pass
            bar.setHeight(2.0)
            try:
                bar.setTextFormat(_text_format(7.0))
            except AttributeError:
                pass
            lay.addLayoutItem(bar)
            bar.attemptMove(QgsLayoutPoint(sx, sy + 6.5, _mm()))
            bar.update()
            sep = "," if lang == "en" else " "
            expr = ("[%% '%s' || replace(format_number(round(map_get(item_variables('Mapa'), 'map_scale')), 0), "
                    "',', '%s') %%]" % (t["scale"].replace("%s", "").replace("'", "''"), sep))
            _label(lay, expr, (sx, sy, sw, 5.5), 9, bold=True, align="left", item_id="Escala numérica")
            # ---- norte
            north = north_arrow(lay, mp, INK, "#A9B4B7")
            _place(north, b["north"])
            lay.addLayoutItem(north)
            # ---- créditos
            info = [{"name": l.name(), "source": l.source(), "provider": l.providerType()} for l in visible]
            try:
                from ..core import settings
                folder = settings.download_dir()
            except Exception:  # noqa: BLE001
                folder = None
            sources = [source.strip()] if source and source.strip() else R.guess_sources(info, folder)
            author = (author or "").strip() or None
            if map_crs.authid() == utm.authid():
                proj_text = "%s (%s)" % (norma.utm_label(zone, hemi, lang), map_crs.authid())
            else:
                proj_text = "%s (%s)" % (map_crs.description(), map_crs.authid())
            lines = norma.credits_lines(proj_text, _datum(map_crs), sources, author, lang=lang, grid_m=step_m)
            _label(lay, "\n".join(lines), b["credits"], 6.5, align="left", item_id="Créditos")
        except Exception:
            for lyr in added_layers:
                QgsProject.instance().removeMapLayer(lyr.id())
            raise
        _manager().addLayout(lay)
        _LAST_CREATED[0] = name
        layer_ids = [l.id() for l in added_layers]

        def undo(lay=lay, layer_ids=layer_ids):
            _manager().removeLayout(lay)
            for lid in layer_ids:
                if QgsProject.instance().mapLayer(lid) is not None:
                    QgsProject.instance().removeMapLayer(lid)

        qtools._push_undo("layout con norma '%s'" % name, undo)
        try:
            qtools.iface.openLayoutDesigner(lay)
        except Exception:  # noqa: BLE001
            pass
        denom = norma.group_thousands(mp.scale(), lang)
        grid_txt = norma.group_thousands(step_m, lang)
        if inset and added_layers:
            msg = ("Creé el layout con norma '%s' (%s %s, escala 1:%s) con marco, cuadrícula UTM cada %s m, "
                   "coordenadas geográficas, mapa de ubicación, título, simbología, escala gráfica y numérica, norte y "
                   "créditos.") % (name, parsed[0], orient, denom, grid_txt)
        else:
            msg = ("Creé el layout con norma '%s' (%s %s, escala 1:%s) con marco, cuadrícula UTM cada %s m, "
                   "coordenadas geográficas, título, simbología, escala gráfica y numérica, norte y créditos."
                   ) % (name, parsed[0], orient, denom, grid_txt)
        if map_crs != pcrs:
            msg += " El mapa va en %s porque el proyecto está en %s (no sirve para medir)." % (
                norma.utm_label(zone, hemi, lang), pcrs.authid())
        if not sources and not source:
            msg += " No reconocí la fuente de las capas: complétala en los créditos."
        return {"message": msg, "layout": name, "scale": mp.scale()}

    return reg


def _text_format(size, bold=False):
    from .map_design_tools import text_format
    return text_format(size, INK, "DemiBold" if bold else "Normal")


def _legend_fonts(legend):
    """Letra de la simbología a tamaño de bloque marginal (la de QGIS por omisión es de 16 y 12 pt)."""
    try:
        from qgis.core import Qgis
        comps = ((Qgis.LegendComponent.Title, 10, True), (Qgis.LegendComponent.Group, 8, True),
                 (Qgis.LegendComponent.Subgroup, 8, True), (Qgis.LegendComponent.SymbolLabel, 8, False))
    except (ImportError, AttributeError):
        from qgis.core import QgsLegendStyle
        comps = ((QgsLegendStyle.Title, 10, True), (QgsLegendStyle.Group, 8, True),
                 (QgsLegendStyle.Subgroup, 8, True), (QgsLegendStyle.SymbolLabel, 8, False))
    for comp, size, bold in comps:
        try:
            legend.rstyle(comp).setTextFormat(_text_format(size, bold))
        except AttributeError:
            try:
                from qgis.PyQt.QtGui import QFont
                font = QFont()
                font.setPointSizeF(size)
                font.setBold(bold)
                legend.setStyleFont(comp, font)
            except Exception:  # noqa: BLE001
                pass
    try:
        legend.setSymbolHeight(3.5)
        legend.setSymbolWidth(6.0)
    except AttributeError:
        pass


def _add_grids(mp, utm, step_m, lang):
    from qgis.PyQt.QtGui import QColor

    from .map_design_tools import text_format

    def fmt(size, color="#3C484D"):
        return text_format(size, color)

    G = QgsLayoutItemMapGrid
    # UTM: líneas finas, coordenadas en metros dentro del marco
    g1 = G("Cuadrícula UTM", mp)
    g1.setCrs(utm)
    g1.setIntervalX(float(step_m))
    g1.setIntervalY(float(step_m))
    g1.setStyle(_enum(G, "GridStyle", "Solid"))
    try:
        g1.setGridLineColor(QColor(90, 90, 90, 120))
        g1.setGridLineWidth(0.12)
    except AttributeError:
        pass
    g1.setFrameStyle(_enum(G, "FrameStyle", "NoFrame"))
    g1.setAnnotationEnabled(True)
    g1.setAnnotationFormat(_enum(G, "AnnotationFormat", "Decimal"))
    g1.setAnnotationPrecision(0)
    try:
        g1.setAnnotationTextFormat(fmt(5.8, "#283338"))
    except AttributeError:
        pass
    inside = _enum(G, "AnnotationPosition", "InsideMapFrame")
    for side in ("Left", "Right", "Top", "Bottom"):
        border = _enum(G, "BorderSide", side)
        g1.setAnnotationPosition(inside, border)
        if side in ("Left", "Right"):
            try:
                g1.setAnnotationDirection(_enum(G, "AnnotationDirection", "Vertical"), border)
            except AttributeError:
                pass
    mp.grids().addGrid(g1)
    # Geográfica: sólo marco cebra y coordenadas en grados y minutos fuera del marco
    wgs = QgsCoordinateReferenceSystem("EPSG:4326")
    ext = QgsCoordinateTransform(mp.crs(), wgs, QgsProject.instance()).transformBoundingBox(mp.extent())
    step_d = norma.geo_interval(min(ext.width(), ext.height()), 3)
    g2 = G("Coordenadas geográficas", mp)
    g2.setCrs(wgs)
    g2.setIntervalX(step_d)
    g2.setIntervalY(step_d)
    g2.setStyle(_enum(G, "GridStyle", "FrameAnnotationsOnly"))
    g2.setFrameStyle(_enum(G, "FrameStyle", "Zebra"))
    g2.setFrameWidth(1.4)
    g2.setAnnotationEnabled(True)
    g2.setAnnotationFormat(_enum(G, "AnnotationFormat", "DegreeMinute"))
    g2.setAnnotationPrecision(0)
    g2.setAnnotationFrameDistance(1.0)
    try:
        g2.setAnnotationTextFormat(fmt(6.4))
    except AttributeError:
        pass
    for side in ("Left", "Right"):
        try:
            g2.setAnnotationDirection(_enum(G, "AnnotationDirection", "Vertical"), _enum(G, "BorderSide", side))
        except AttributeError:
            pass
    mp.grids().addGrid(g2)
    mp.refresh()
