"""Mapas de población de México con el Censo 2020 (core/poblacion.py): pedido de Chuy para sus clases.

- make_population_map(topic, level, state): población absoluta y relativa, crecimiento 2010-2020, población urbana,
  hablantes de lengua indígena, población afromexicana, saldo neto migratorio y PEA de todo el país, por estado,
  municipio o localidad; también la pirámide de población (nacional o de un estado) como imagen.

Los datos y contornos vienen dentro del complemento (`resources/censo_mx/`): sin Internet y en segundos. Lo pesado
(OGR) va en otro hilo; el resultado es un GPKG en `<descargas>/INEGI_Censo/mapas_mexico/`.
"""

import os
import time

from .registry import Param, ToolError


def _folder():
    from .source_tools import ask_download_dir
    root = ask_download_dir()
    if not root:
        from ..core import settings
        root = settings.data_dir()
    path = os.path.join(os.path.normpath(root), "INEGI_Censo", "mapas_mexico")
    os.makedirs(path, exist_ok=True)
    return path


FIELDS = [("NOMBRE", "Nombre"), ("ENTIDAD", "Estado"), ("POBTOT", "Población total 2020"),
          ("POB2010", "Población total 2010"), ("AREA_KM2", "Superficie (km²)"), ("DENS", "Densidad (hab/km²)"),
          ("PCT_NAC", "% de la población nacional"), ("TCMA", "Tasa de crecimiento media anual 2010-2020 (%)"),
          ("P3YM_HLI", "Hablantes de lengua indígena (3 años y más)"), ("PCT_HLI", "% hablantes de lengua indígena"),
          ("POB_AFRO", "Población afromexicana"), ("PCT_AFRO", "% población afromexicana"),
          ("PEA", "Población económicamente activa"), ("PCT_PEA", "Tasa de participación económica (%)"),
          ("POB_URB", "Población urbana (localidades de 2 500 y más)"), ("PCT_URB", "% población urbana"),
          ("INMIG", "Inmigrantes 2015-2020 (5 años y más)"), ("EMIG", "Emigrantes 2015-2020 (5 años y más)"),
          ("SALDO", "Saldo neto migratorio 2015-2020"), ("SALDO_PCT", "Saldo neto migratorio (%)")]
TEXT = {"NOMBRE", "ENTIDAD", "MUNICIPIO"}


def write_layers(topic, level, out):
    """GPKG con la capa del mapa (y la de apoyo). Sólo OGR + tablas: va en otro hilo.

    Devuelve [(capa, título, campo, tipo)] y {CVEGEO: registro} para el resumen."""
    from osgeo import ogr, osr
    from ..core import poblacion as P
    src_path = os.path.join(P.DATA, P.GEOMETRY)
    src = ogr.Open(src_path)
    if src is None:
        raise ToolError("Falta el archivo de contornos de México dentro del complemento (%s). Reinstala Owen."
                        % P.GEOMETRY)
    states = P.table("estados")
    national = states.get("00")
    if os.path.exists(out):
        os.remove(out)
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(out)
    if ds is None:
        raise ToolError("No pude crear %s (¿está abierto en otro programa?)." % out)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(6372)
    made = []

    def polygons(name, geo_layer, rows, fields):
        lyr_in = src.GetLayerByName(geo_layer)
        dst = ds.CreateLayer(name, srs, ogr.wkbMultiPolygon, ["FID=fid"])
        dst.CreateField(ogr.FieldDefn("CVEGEO", ogr.OFTString))
        for f, _a in fields:
            dst.CreateField(ogr.FieldDefn(f, ogr.OFTString if f in TEXT else ogr.OFTReal))
        ds.StartTransaction()
        n = 0
        lyr_in.ResetReading()
        for feat in lyr_in:
            key = feat.GetField("CVEGEO")
            rec = rows.get(key)
            if rec is None:
                continue
            rec = P.derive(dict(rec, AREA_KM2=rec.get("AREA_KM2") or feat.GetField("AREA_KM2")), national)
            rows[key] = rec
            o = ogr.Feature(dst.GetLayerDefn())
            o.SetField("CVEGEO", key)
            for f, _a in fields:
                if rec.get(f) is not None:
                    o.SetField(f, rec[f])
            o.SetGeometry(feat.GetGeometryRef().Clone())
            dst.CreateFeature(o)
            n += 1
        ds.CommitTransaction()
        return n

    def points(name, rows, fields, centroid_of=None):
        dst = ds.CreateLayer(name, srs, ogr.wkbPoint, ["FID=fid"])
        dst.CreateField(ogr.FieldDefn("CVEGEO", ogr.OFTString))
        for f, _a in fields:
            dst.CreateField(ogr.FieldDefn(f, ogr.OFTString if f in TEXT else ogr.OFTReal))
        geo = osr.SpatialReference()
        geo.ImportFromEPSG(4326)
        try:
            geo.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
            srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        except AttributeError:
            pass
        tr = osr.CoordinateTransformation(geo, srs)
        cent = {}
        if centroid_of:
            lyr_in = src.GetLayerByName(centroid_of)
            lyr_in.ResetReading()
            for feat in lyr_in:
                g = feat.GetGeometryRef()
                p = g.PointOnSurface() if hasattr(g, "PointOnSurface") else g.Centroid()
                cent[feat.GetField("CVEGEO")] = p.Clone()
        ds.StartTransaction()
        n = 0
        for key in sorted(rows, key=lambda k: -(rows[k].get("POBTOT") or 0)):   # chicos encima de los grandes
            rec = rows[key]
            if centroid_of:
                g = cent.get(key)
            else:
                if rec.get("LON") is None or rec.get("LAT") is None:
                    continue
                g = ogr.Geometry(ogr.wkbPoint)
                g.AddPoint_2D(float(rec["LON"]), float(rec["LAT"]))
                g.Transform(tr)
            if g is None:
                continue
            o = ogr.Feature(dst.GetLayerDefn())
            o.SetField("CVEGEO", key)
            for f, _a in fields:
                if rec.get(f) is not None:
                    o.SetField(f, rec[f])
            o.SetGeometry(g)
            dst.CreateFeature(o)
            n += 1
        ds.CommitTransaction()
        return n

    t = P.TOPICS[topic]
    st_rows = {k: v for k, v in states.items() if k != "00"}
    if level == "localidades":            # urbana: fondo estatal + puntos
        polygons("estados", "estados", st_rows, [f for f in FIELDS if f[0] in ("NOMBRE", "POBTOT", "POB_URB",
                                                                               "PCT_URB")])
        made.append(("estados", "% de población urbana por estado", "PCT_URB", "coropleta"))
        locs = P.table("localidades")
        points("localidades", locs, [("NOMBRE", "Localidad"), ("MUNICIPIO", "Municipio"), ("ENTIDAD", "Estado"),
                                     ("POBTOT", "Población total 2020")])
        made.insert(0, ("localidades", "Localidades urbanas (2 500 habitantes y más)", "POBTOT", "circulos"))
        rows = st_rows
    else:
        rows = st_rows if level == "estados" else P.table("municipios")
        keep = [f for f in FIELDS if f[0] in ("NOMBRE", "ENTIDAD", "POBTOT", "AREA_KM2", "POB2010")
                or f[0] == t["field"] or f[0] in _extra(topic)]
        if level == "estados":
            keep = [f for f in keep if f[0] != "ENTIDAD"]
        polygons(level, level, rows, keep)
        made.append((level, t["label"], t["field"], t["kind"]))
        if t.get("circles"):
            points(level + "_puntos", rows, [f for f in keep if f[0] in ("NOMBRE", "POBTOT")], centroid_of=level)
            made.insert(0, (level + "_puntos", "Población total 2020", "POBTOT", "circulos"))
    ds = None
    return made, rows


def _extra(topic):
    return {"poblacion": ["DENS", "PCT_NAC"], "crecimiento": ["TCMA", "POB2010"], "indigena": ["P3YM_HLI", "PCT_HLI"],
            "afro": ["POB_AFRO", "PCT_AFRO"], "pea": ["PEA", "PCT_PEA"], "urbana": ["POB_URB", "PCT_URB"],
            "migracion": ["INMIG", "EMIG", "SALDO", "SALDO_PCT"]}.get(topic, [])


def diverging_breaks(values, center, classes=6):
    """Cortes simétricos alrededor de `center` (0 para el saldo migratorio, el promedio nacional para el crecimiento)."""
    vals = sorted(v for v in values if v is not None)
    if not vals:
        return []
    span = max(abs(vals[0] - center), abs(vals[-1] - center)) or 1.0
    half = classes // 2
    steps = [span * k / half for k in range(1, half + 1)]
    lows = [center - s for s in reversed(steps)]
    highs = [center + s for s in steps]
    return lows + [center] + highs           # classes + 1 cortes


def draw_pyramid(rows, title, subtitle, path, width=1600, height=1200):
    """Pirámide de población (porcentajes del total) en PNG con QPainter."""
    from qgis.PyQt.QtCore import QRectF, Qt
    from qgis.PyQt.QtGui import QColor, QFont, QImage, QPainter, QPen
    from ..core import poblacion as P
    total = float(sum(r[1] + r[2] for r in rows)) or 1.0
    pm = [100.0 * r[1] / total for r in rows]
    pf = [100.0 * r[2] / total for r in rows]
    top_pct = max(max(pm), max(pf))
    lim = max(1.0, float(int(top_pct + 0.999)))
    img = QImage(width, height, QImage.Format.Format_ARGB32)
    img.fill(QColor("white"))
    qp = QPainter(img)
    qp.setRenderHint(QPainter.RenderHint.Antialiasing)

    def font(px, bold=False):
        f = QFont("Segoe UI")
        f.setPixelSize(px)
        f.setBold(bold)
        return f
    L, R, T, B = 110, 110, 170, 150
    mid = 140                                # franja central con las edades
    W = (width - L - R - mid) / 2.0
    H = height - T - B
    bh = H / len(rows)
    cx_l, cx_r = L + W, L + W + mid
    qp.setPen(QColor("#222"))
    qp.setFont(font(40, True))
    qp.drawText(QRectF(0, 30, width, 54), Qt.AlignmentFlag.AlignHCenter, title)
    qp.setFont(font(24))
    qp.setPen(QColor("#555"))
    qp.drawText(QRectF(0, 88, width, 34), Qt.AlignmentFlag.AlignHCenter, subtitle)
    men, women = QColor("#3B7DBF"), QColor("#D9667A")
    for i, (g, _m, _f) in enumerate(rows):
        y = T + H - (i + 1) * bh
        wm, wf = W * pm[i] / lim, W * pf[i] / lim
        qp.fillRect(QRectF(cx_l - wm, y + 2, wm, bh - 4), men)
        qp.fillRect(QRectF(cx_r, y + 2, wf, bh - 4), women)
        qp.setPen(QColor("#333"))
        qp.setFont(font(21))
        qp.drawText(QRectF(cx_l, y, mid, bh), Qt.AlignmentFlag.AlignCenter, P.age_label(g))
        qp.setFont(font(17))
        qp.setPen(QColor("#444"))
        qp.drawText(QRectF(cx_l - wm - 90, y, 84, bh), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    "%.1f" % pm[i])
        qp.drawText(QRectF(cx_r + wf + 6, y, 84, bh), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    "%.1f" % pf[i])
    # eje de porcentajes
    qp.setPen(QPen(QColor("#888"), 2))
    y0 = T + H + 6
    qp.drawLine(int(L), int(y0), int(cx_l), int(y0))
    qp.drawLine(int(cx_r), int(y0), int(cx_r + W), int(y0))
    qp.setFont(font(19))
    step = 1.0 if lim <= 6 else 2.0
    k = 0.0
    while k <= lim + 1e-9:
        for x in (cx_l - W * k / lim, cx_r + W * k / lim):
            qp.drawLine(int(x), int(y0), int(x), int(y0 + 10))
            qp.drawText(QRectF(x - 40, y0 + 12, 80, 28), Qt.AlignmentFlag.AlignHCenter, "%g" % k)
        k += step
    qp.setFont(font(22))
    qp.setPen(QColor("#333"))
    qp.drawText(QRectF(0, y0 + 44, width, 30), Qt.AlignmentFlag.AlignHCenter, "Porcentaje de la población total")
    qp.setFont(font(28, True))
    qp.setPen(men)
    qp.drawText(QRectF(L, T - 46, W, 40), Qt.AlignmentFlag.AlignHCenter, "Hombres")
    qp.setPen(women)
    qp.drawText(QRectF(cx_r, T - 46, W, 40), Qt.AlignmentFlag.AlignHCenter, "Mujeres")
    qp.setFont(font(18))
    qp.setPen(QColor("#666"))
    qp.drawText(QRectF(0, height - 44, width - 30, 30), Qt.AlignmentFlag.AlignRight, "Fuente: " + P.SOURCE + ".")
    qp.end()
    if not img.save(path):
        raise ToolError("No pude guardar la imagen en %s." % path)
    return path


def register(qtools):
    reg = qtools.registry

    def _style(lyr, field, kind, ramp, rows_values, center=None, label=""):
        from qgis.core import (QgsClassificationJenks, QgsGraduatedSymbolRenderer, QgsProperty, QgsRendererRange,
                               QgsSingleSymbolRenderer, QgsStyle, QgsSymbol, QgsSymbolLayer,
                               QgsDataDefinedSizeLegend)
        from qgis.PyQt.QtGui import QColor
        if kind == "circulos":
            vals = [v for v in rows_values if v]
            vmax = max(vals) if vals else 1
            sym = QgsSymbol.defaultSymbol(lyr.geometryType())
            many = len(vals) > 300                 # localidades: miles de puntos, círculos más chicos
            # azul sobre las coropletas amarillo-rojo; naranja sobre el fondo azul de la población urbana
            sym.setColor(QColor(230, 85, 13, 150) if ramp == "Blues" else QColor(33, 102, 172, 150))
            sl = sym.symbolLayer(0)
            try:
                sl.setStrokeColor(QColor(255, 255, 255, 220))
                sl.setStrokeWidth(0.15 if many else 0.3)
            except AttributeError:
                pass
            big = 8.0 if many else 14.0           # mm del círculo más grande (área proporcional a la población)
            expr = 'max(%s, coalesce(%s * sqrt("%s" / %s), 0))' % (0.8 if many else 1.5, big, field, float(vmax))
            sym.setDataDefinedSize(QgsProperty.fromExpression(expr))
            r = QgsSingleSymbolRenderer(sym)
            try:
                leg = QgsDataDefinedSizeLegend()
                leg.setTitle(label)
                r.setDataDefinedSizeLegend(leg)
            except Exception:  # noqa: BLE001 - leyenda de tamaños opcional
                pass
            lyr.setRenderer(r)
            return
        ramp_obj = QgsStyle.defaultStyle().colorRamp(ramp) or QgsStyle.defaultStyle().colorRamp("Reds")
        r = QgsGraduatedSymbolRenderer(field)
        r.setSourceSymbol(QgsSymbol.defaultSymbol(lyr.geometryType()))
        r.setSourceColorRamp(ramp_obj)
        if kind == "divergente":
            breaks = diverging_breaks(rows_values, center or 0.0)
            ranges = []
            n = len(breaks) - 1
            for i in range(n):
                sym = QgsSymbol.defaultSymbol(lyr.geometryType())
                # RdBu: rojo = bajo, azul = alto
                sym.setColor(ramp_obj.color(i / float(max(1, n - 1))))
                lo, hi = breaks[i], breaks[i + 1]
                ranges.append(QgsRendererRange(lo, hi, sym, "%.2f a %.2f" % (lo, hi)))
            r = QgsGraduatedSymbolRenderer(field, ranges)
        else:
            r.setClassificationMethod(QgsClassificationJenks())
            r.updateClasses(lyr, 5)
        ranges = r.ranges()               # guardar la lista: un temporal deja el símbolo colgando (se cae QGIS)
        for i, rg in enumerate(ranges):
            sym = rg.symbol().clone()
            try:
                sym.symbolLayer(0).setStrokeColor(QColor(255, 255, 255, 200))
                sym.symbolLayer(0).setStrokeWidth(0.1)
            except AttributeError:
                pass
            r.updateRangeSymbol(i, sym)
        lyr.setRenderer(r)

    @reg.tool("make_population_map",
              "Mapas de población de México con el Censo 2020 de INEGI, de todo el país y sin Internet: población "
              "absoluta y relativa (densidad), crecimiento 2010-2020, pirámide de población (imagen; nacional o de "
              "un estado), población urbana (localidades de 2 500 y más), hablantes de lengua indígena, población "
              "afromexicana, saldo neto migratorio 2015-2020 y población económicamente activa. Escala estatal, "
              "municipal o por localidad según el tema.",
              [Param("topic", "string", "poblacion | crecimiento | piramide | urbana | indigena | afro | migracion | "
                                        "pea"),
               Param("level", "string", "estados | municipios | localidades | nacional (vacío = la escala usual del "
                                        "tema)", required=False),
               Param("state", "string", "sólo para la pirámide: estado («Colima»); vacío = nacional", required=False)],
              risk="read",
              aliases={"tema": "topic", "map": "topic", "mapa": "topic", "theme": "topic", "escala": "level",
                       "nivel": "level", "scale": "level", "estado": "state", "entidad": "state"})
    def make_population_map(topic, level=None, state=None):
        from ..core import poblacion as P
        from .source_tools import _in_thread
        key = topic if topic in P.TOPICS else P.topic_of(str(topic or ""))
        if not key:
            raise ToolError("¿Qué mapa de población? Puedo hacer: población absoluta y relativa, crecimiento "
                            "2010-2020, pirámide de población, población urbana, lengua indígena, afromexicana, "
                            "saldo neto migratorio y población económicamente activa.")
        if not P.available():
            raise ToolError("Faltan los datos del Censo de México dentro del complemento (resources/censo_mx). "
                            "Reinstala Owen con el ZIP más nuevo.")
        lv = P.level_for(key, level)
        t0 = time.time()
        folder = _folder()
        if key == "piramide":
            cve = P.state_key(state) if state else None
            if state and not cve:
                raise ToolError("No reconozco el estado «%s»." % state)
            states = P.table("estados")
            rec = states.get(cve or "00")
            rows = P.pyramid(rec or {})
            if not rows:
                raise ToolError("La tabla del Censo no trae los grupos de edad de %s." % (state or "México"))
            place = "Estados Unidos Mexicanos" if not cve else rec["NOMBRE"]
            path = os.path.join(folder, "piramide_%s.png" % ("nacional" if not cve else cve))
            info = P.pyramid_summary(rows)
            draw_pyramid(rows, P.title_for(key), "%s · %s habitantes" % (place, "{:,}".format(rec.get("POBTOT") or info["total"])), path)
            lines = ["Pirámide de población 2020 de %s:" % place, "",
                     "- 0 a 14 años: %s %%; 15 a 64: %s %%; 65 y más: %s %%." % (info["pct_young"], info["pct_work"],
                                                                                 info["pct_old"]),
                     "- %s hombres por cada 100 mujeres; razón de dependencia: %s." % (info["ratio"],
                                                                                       info["dependency"]),
                     "- " + info["shape"],
                     "", "Imagen: %s" % path, "Fuente: %s." % P.SOURCE]
            return {"message": "\n".join(lines), "image": path, "files": [path], "seconds": round(time.time() - t0, 1)}
        out = os.path.join(folder, "%s_%s.gpkg" % (key, lv))
        _release(out)
        made, rows = _in_thread(lambda: write_layers(key, lv, out))
        from qgis.core import QgsProject, QgsVectorLayer
        proj = QgsProject.instance()
        tree = proj.layerTreeRoot()
        title = P.title_for(key)
        ids = []
        alias = dict(FIELDS)
        nat = P.table("estados").get("00") or {}
        center = 0.0
        if key == "crecimiento":
            center = P.growth_rate(nat.get("POB2010"), nat.get("POBTOT")) or 0.0
        for lname, ltitle, field, kind in reversed(made):
            name = "%s — %s" % (title, ltitle) if len(made) > 1 else title
            for node in tree.findLayers():
                if node.name() == name:
                    proj.removeMapLayer(node.layerId())
            lyr = QgsVectorLayer("%s|layername=%s" % (out, lname), name, "ogr")
            if not lyr.isValid():
                raise ToolError("No pude abrir la capa que preparé (%s)." % out)
            for i, f in enumerate(lyr.fields()):
                if f.name() in alias:
                    lyr.setFieldAlias(i, alias[f.name()])
            values = []
            for feat in lyr.getFeatures():
                v = feat[field]
                try:
                    values.append(float(v))
                except (TypeError, ValueError):
                    pass
            _style(lyr, field, kind, P.TOPICS[key].get("ramp", "Reds"), values, center, alias.get(field, field))
            proj.addMapLayer(lyr, False)
            tree.insertLayer(0, lyr)
            lid = lyr.id()
            ids.append(lid)
            qtools._push_undo("capa '%s'" % name, lambda lid=lid: QgsProject.instance().removeMapLayer(lid))
        try:
            from qgis.utils import iface
            lyr = proj.mapLayer(ids[-1])
            canvas = iface.mapCanvas()
            from qgis.core import QgsCoordinateTransform
            ext = QgsCoordinateTransform(lyr.crs(), canvas.mapSettings().destinationCrs(), proj) \
                .transformBoundingBox(lyr.extent())
            canvas.setExtent(ext.buffered(ext.width() * 0.03))
            canvas.refresh()
        except Exception:  # noqa: BLE001 - sin lienzo (pruebas)
            pass
        field = P.TOPICS[key].get("field")
        if lv == "localidades":
            field = "PCT_URB"
        ranked = sorted([r for r in rows.values() if r.get(field) is not None], key=lambda r: r[field], reverse=True)
        unit = "%" if field.startswith(("PCT", "SALDO_PCT", "TCMA")) else ""
        fmt = (lambda r: "%s (%s%s)" % (r["NOMBRE"] + (", " + r["ENTIDAD"] if r.get("ENTIDAD") else ""),
                                        "{:,}".format(round(r[field], 2)) if unit else "{:,}".format(round(r[field])),
                                        " %" if unit else ""))
        lines = [{"estados": "Mapa listo: «%s» (por estado).", "municipios": "Mapa listo: «%s» (por municipio).",
                  "localidades": "Mapa listo: «%s» (por localidad)."}[lv] % title, P.legend_note(key, lv)]
        if ranked:
            lines.append("Más alto: %s." % "; ".join(fmt(r) for r in ranked[:3]))
            lines.append("Más bajo: %s." % "; ".join(fmt(r) for r in ranked[-3:][::-1]))
        if key == "crecimiento" and center:
            lines.append("Promedio nacional: %s %% anual." % ("%.2f" % center))
        if key == "migracion" and not ranked:
            lines.append("La tabla no trae el saldo migratorio.")
        if key == "urbana" and nat.get("POB_URB") and nat.get("POBTOT"):
            lines.append("En México, %s %% de la población vive en localidades urbanas." % (
                "%.1f" % (100.0 * nat["POB_URB"] / nat["POBTOT"])))
        lines.append("Archivo: %s" % out)
        lines.append("Fuente: %s." % (P.SOURCE_2010 if key == "crecimiento" else
                                      P.SOURCE_MIG if key == "migracion" else P.SOURCE))
        lines.append("Para imprimirlo pídeme «haz el mapa con norma».")
        return {"message": "\n".join(lines), "layers": ids, "files": [out], "seconds": round(time.time() - t0, 1)}

    def _release(path):
        from qgis.core import QgsProject
        proj = QgsProject.instance()
        for lid, lyr in list(proj.mapLayers().items()):
            try:
                src = lyr.source().split("|")[0]
            except Exception:  # noqa: BLE001
                continue
            if os.path.normcase(os.path.abspath(src)) == os.path.normcase(os.path.abspath(path)):
                proj.removeMapLayer(lid)

    return reg
