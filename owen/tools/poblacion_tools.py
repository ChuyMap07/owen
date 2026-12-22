"""Mapas de población de México con el Censo de INEGI (core/poblacion.py): pedido de Chuy para sus clases.

- make_population_map(topic, variable, level, states, state): población absoluta y relativa, crecimiento 2010-2020,
  pirámide de población, población urbana, lengua indígena, afromexicana, saldo neto migratorio, PEA o CUALQUIER
  variable del Censo, de todo el país o de los estados pedidos, por estado, municipio o localidad.

Los datos NO vienen dentro del complemento: la primera vez se bajan de INEGI (core/poblacion_data.py) a
`<descargas>/INEGI_Censo/nacional/` y después se reusan. Red y OGR van en otro hilo; el resultado es un GPKG en
`<descargas>/INEGI_Censo/mapas_mexico/`.
"""

import os
import time

from .registry import Param, ToolError


def _pastel_ramp(name="pastel", diverging=False):
    """Rampa de QGIS con los pasteles de core/pastel.py (azul, amarillo, verde y morado)."""
    from qgis.core import QgsGradientColorRamp, QgsGradientStop
    from qgis.PyQt.QtGui import QColor
    from ..core import pastel
    c = pastel.ramp(name, 5, diverging=diverging)
    return QgsGradientColorRamp(QColor(c[0]), QColor(c[-1]), False,
                                [QgsGradientStop(i / 4.0, QColor(c[i])) for i in (1, 2, 3)])


def _root():
    from .source_tools import ask_download_dir
    root = ask_download_dir()
    if not root:
        raise ToolError("No hice el mapa: falta elegir la carpeta de descargas (ahí guardo lo que bajo de INEGI).")
    return os.path.normpath(root)


def _folder(root):
    path = os.path.join(root, "INEGI_Censo", "mapas_mexico")
    os.makedirs(path, exist_ok=True)
    return path


def ensure_data(root, needs, fetch, notify=lambda pct, text: None, cancelled=lambda: False, opener=None):
    """Baja de INEGI y arma lo que falte. needs ⊂ {tablas, 2010, migracion, contornos}. Va en otro hilo.

    fetch(url, path, progress, cancelled) baja con reanudación (marco._fetch). Devuelve lo que bajó (para el mensaje).
    """
    import json as _json
    import urllib.request
    import zipfile
    from ..core import poblacion_data as D
    p = D.paths(root)
    os.makedirs(D.folder(root), exist_ok=True)
    got = []

    def prog(base, span, label):
        return lambda done, total: notify(base + span * (done / float(total) if total else 0.5),
                                          "%s (%.1f MB)…" % (label, done / 1048576.0))
    if "tablas" in needs and not (os.path.exists(p["estados"]) and os.path.exists(p["municipios"])):
        if not os.path.exists(p["iter2020"]):
            notify(2, "Bajo de INEGI el Censo 2020 de todo el país (36 MB, sólo esta vez)…")
            fetch(D.ITER2020, p["iter2020"] + ".part", prog(2, 30, "Bajo el Censo 2020"), cancelled)
            os.replace(p["iter2020"] + ".part", p["iter2020"])
            got.append("Censo 2020 nacional (ITER)")
        notify(33, "Leo el Censo 2020 (2,469 municipios y 190 mil localidades)…")
        try:
            st, mu, lo = D.read_2020(p["iter2020"])
        except (zipfile.BadZipFile, ValueError, KeyError):
            os.remove(p["iter2020"])
            raise ToolError("El archivo del Censo 2020 llegó dañado; lo borré. Pídemelo otra vez para bajarlo de nuevo.")
        D.write_tables(root, st, mu, lo)
        with open(os.path.join(D.folder(root), D.README), "w", encoding="utf-8") as fh:
            fh.write(D.readme_text(root))
    if "2010" in needs and not os.path.exists(p["pob2010"]):
        os.makedirs(p["iter2010"], exist_ok=True)
        pop, fetched = {}, 0
        for i in range(1, 33):
            if cancelled():
                from ..core.inegi import Cancelled
                raise Cancelled()
            z = os.path.join(p["iter2010"], "iter_%02ddbf10.zip" % i)
            notify(40 + i * 0.6, "Bajo el Censo 2010 de INEGI, estado %d de 32…" % i)
            if not os.path.exists(z):
                fetch(D.ITER2010 % i, z + ".part", None, cancelled)
                os.replace(z + ".part", z)
                fetched += 1
            pop.update(D.read_2010(z))
        pop["00"] = sum(v for k, v in pop.items() if len(k) == 2 and v)
        D.write_csv(p["pob2010"], [{"CVEGEO": k, "POB2010": v} for k, v in sorted(pop.items())], ["CVEGEO", "POB2010"])
        if fetched:
            got.append("Censo 2010 (%d estados)" % fetched)
    if "migracion" in needs and not os.path.exists(p["migracion"]):
        notify(62, "Pido a INEGI el tabulado de migración entre estados…")
        ua = {"User-Agent": "Mozilla/5.0 (Owen QGIS)", "Accept": "application/json"}
        with urllib.request.urlopen(urllib.request.Request(D.migration_query(), headers=ua),  # nosec B310 - INEGI
                                    timeout=60) as r:
            query = r.read()
        req = urllib.request.Request(D.PXWEB + "/datatable", data=query, method="POST",
                                     headers=dict(ua, **{"Content-Type": "application/json"}))
        with urllib.request.urlopen(req, timeout=90) as r:  # nosec B310 - INEGI
            table = D.parse_migration(_json.loads(r.read().decode("utf-8")))
        rows = [dict(v, CVEGEO=k) for k, v in sorted(table.items()) if not k.startswith("_")]
        D.write_csv(p["migracion"], rows, ["CVEGEO", "INMIG", "EMIG", "SALDO"])
        got.append("tabulado de migración %s" % table.get("_year", ""))
    if "contornos" in needs and not os.path.exists(p["contornos"]):
        if not os.path.exists(p["marco"]):
            notify(64, "Bajo de INEGI los contornos de estados y municipios (Marco Geoestadístico 2020, %d MB, sólo "
                       "esta vez)…" % D.MARCO2020_MB)
            fetch(D.MARCO2020, p["marco"] + ".part", prog(64, 30, "Bajo el Marco Geoestadístico 2020"), cancelled)
            os.replace(p["marco"] + ".part", p["marco"])
            got.append("Marco Geoestadístico 2020 (contornos)")
        notify(95, "Preparo los contornos de estados y municipios…")
        build_contours(p["marco"], p["contornos"])
    return got


def build_contours(zpath, out):
    """GPKG con capas «estados» y «municipios» (CVEGEO, AREA_KM2) del Marco integrado, en EPSG:6372."""
    import zipfile
    from osgeo import ogr, osr
    tmp = out[:-5] + "_tmp.gpkg"
    if os.path.exists(tmp):
        os.remove(tmp)
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(tmp)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(6372)
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        for layer, stem in (("estados", "00ent"), ("municipios", "00mun")):
            shp = [n for n in names if os.path.basename(n).lower() == stem + ".shp"]
            if not shp:
                raise ToolError("El Marco Geoestadístico descargado no trae %s." % stem)
            src = ogr.Open("/vsizip/%s/%s" % (zpath.replace("\\", "/"), shp[0]))
            lyr = src.GetLayer(0)
            dst = ds.CreateLayer(layer, srs, ogr.wkbMultiPolygon, ["FID=fid"])
            dst.CreateField(ogr.FieldDefn("CVEGEO", ogr.OFTString))
            dst.CreateField(ogr.FieldDefn("AREA_KM2", ogr.OFTReal))
            ds.StartTransaction()
            for f in lyr:
                g = f.GetGeometryRef()
                if g is None:
                    continue
                o = ogr.Feature(dst.GetLayerDefn())
                o.SetField("CVEGEO", f.GetField("CVEGEO"))
                o.SetField("AREA_KM2", round(g.GetArea() / 1e6, 3))
                o.SetGeometry(ogr.ForceToMultiPolygon(g.Clone()))
                dst.CreateFeature(o)
            ds.CommitTransaction()
            src = None
    ds = None
    os.replace(tmp, out)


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


def load_tables(root):
    """Tablas armadas en la carpeta nacional: (estados, municipios) con la población 2010 y la migración ya unidas."""
    from ..core import poblacion as P
    from ..core import poblacion_data as D
    p = D.paths(root)
    states, muns = P.read_csv(p["estados"]), P.read_csv(p["municipios"])
    if os.path.exists(p["pob2010"]):
        for key, rec in P.read_csv(p["pob2010"]).items():
            tab = states if len(key) == 2 else muns
            if key in tab:
                tab[key]["POB2010"] = rec.get("POB2010")
    if os.path.exists(p["migracion"]):
        for key, rec in P.read_csv(p["migracion"]).items():
            if key in states:
                states[key].update({k: rec.get(k) for k in ("INMIG", "EMIG", "SALDO")})
    return states, muns


def write_layers(root, topic, level, out, states_filter=None, variable=None):
    """GPKG con la capa del mapa (y la de apoyo). Sólo OGR + tablas: va en otro hilo.

    Devuelve [(capa, título, campo, tipo)] y {CVEGEO: registro} para el resumen."""
    from osgeo import ogr, osr
    from ..core import poblacion as P
    from ..core import poblacion_data as D
    src = ogr.Open(D.paths(root)["contornos"])
    if src is None:
        raise ToolError("No pude abrir los contornos de México (%s). Bórralo y pídeme el mapa otra vez."
                        % D.paths(root)["contornos"])
    states, muns = load_tables(root)
    national = states.get("00")
    keep_key = (lambda k: k[:2] in states_filter) if states_filter else (lambda k: True)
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
            rec = P.derive(dict(rec, AREA_KM2=feat.GetField("AREA_KM2")), national, variable)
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
                if feat.GetField("CVEGEO") in rows:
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

    t = P.info(topic, variable)
    st_rows = {k: v for k, v in states.items() if k != "00" and keep_key(k)}
    mu_rows = None
    if level == "localidades":            # urbana: fondo estatal (o municipal si hay estados elegidos) + puntos
        back = "municipios" if states_filter else "estados"
        rows = st_rows if back == "estados" else {k: v for k, v in muns.items() if keep_key(k)}
        fields = [f for f in FIELDS if f[0] in ("NOMBRE", "ENTIDAD", "POBTOT", "POB_URB", "PCT_URB")]
        if back == "estados":
            fields = [f for f in fields if f[0] != "ENTIDAD"]
        polygons(back, back, rows, fields)
        made.append((back, "% de población urbana por " + ("estado" if back == "estados" else "municipio"),
                     "PCT_URB", "coropleta"))
        locs = {k: v for k, v in P.read_csv(D.paths(root)["localidades"]).items() if keep_key(k)}
        points("localidades", locs, [("NOMBRE", "Localidad"), ("MUNICIPIO", "Municipio"), ("ENTIDAD", "Estado"),
                                     ("POBTOT", "Población total 2020")])
        made.insert(0, ("localidades", "Localidades urbanas (2 500 habitantes y más)", "POBTOT", "circulos"))
    else:
        if level == "estados":
            rows = st_rows
        else:
            mu_rows = {k: v for k, v in muns.items() if keep_key(k)}
            rows = mu_rows
        names = ["NOMBRE", "ENTIDAD", "POBTOT", "AREA_KM2", "POB2010", t["field"]] + _extra(topic)
        alias = dict(FIELDS)
        if variable:
            names += [variable, P.censo.denominator(variable)]
            alias.setdefault(variable, P.censo.LABEL.get(variable, variable))
            den = P.censo.denominator(variable)
            if den:
                alias.setdefault(den, P.censo.LABEL.get(den, den))
            alias.setdefault(t["field"], t["label"])
        keep = []
        for f in names:
            if f and f not in [k for k, _a in keep] and not (level == "estados" and f == "ENTIDAD") \
                    and not (topic != "crecimiento" and f == "POB2010"):
                keep.append((f, alias.get(f, f)))
        polygons(level, level, rows, keep)
        made.append((level, t["label"], t["field"], t["kind"]))
        if t.get("circles"):
            points(level + "_puntos", rows, [f for f in keep if f[0] in ("NOMBRE", "POBTOT")], centroid_of=level)
            made.insert(0, (level + "_puntos", "Población total 2020", "POBTOT", "circulos"))
    ds = None
    return made, rows


_VAR_TOPIC = {"P3YM_HLI": "indigena", "POB_AFRO": "afro", "PEA": "pea", "POBTOT": "poblacion"}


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
                               QgsSingleSymbolRenderer, QgsStyle, QgsSymbol,
                               QgsDataDefinedSizeLegend)
        from qgis.PyQt.QtGui import QColor
        if kind == "circulos":
            vals = [v for v in rows_values if v]
            vmax = max(vals) if vals else 1
            sym = QgsSymbol.defaultSymbol(lyr.geometryType())
            many = len(vals) > 300                 # localidades: miles de puntos, círculos más chicos
            # azul sobre las coropletas amarillo-rojo; naranja sobre el fondo azul de la población urbana
            sym.setColor(QColor(122, 100, 185, 135) if ramp in ("pastel", "morada") or "wada" in ramp else QColor(230, 85, 13, 150) if ramp == "Blues" else QColor(33, 102, 172, 150))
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
        ramp_obj = _pastel_ramp(ramp, kind == "divergente") if ramp in ("pastel", "vivo", "morada") or "wada" in ramp else \
            QgsStyle.defaultStyle().colorRamp(ramp) or QgsStyle.defaultStyle().colorRamp("Reds")
        r = QgsGraduatedSymbolRenderer(field)
        r.setSourceSymbol(QgsSymbol.defaultSymbol(lyr.geometryType()))
        r.setSourceColorRamp(ramp_obj)
        if kind == "divergente":
            breaks = diverging_breaks(rows_values, center or 0.0)
            ranges = []
            n = len(breaks) - 1
            for i in range(n):
                sym = QgsSymbol.defaultSymbol(lyr.geometryType())
                # RdBu: rojo = bajo, azul = alto; pastel: morado = bajo, verde = alto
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
              "Mapas de población de México con el Censo de INEGI (lo baja la primera vez): población absoluta y "
              "relativa (densidad), crecimiento 2010-2020, pirámide de población (imagen; nacional o de un estado), "
              "población urbana (localidades de 2 500 y más), hablantes de lengua indígena, población afromexicana, "
              "saldo neto migratorio 2015-2020, población económicamente activa o CUALQUIER variable del Censo "
              "(viviendas con internet, escolaridad, discapacidad…). De todo el país o de los estados pedidos, por "
              "estado, municipio o localidad.",
              [Param("topic", "string", "poblacion | crecimiento | piramide | urbana | indigena | afro | migracion | "
                                        "pea | variable (vacío si das variable)", required=False),
               Param("variable", "string", "variable del Censo por nombre o clave (VPH_INTER, «escolaridad»…) "
                                           "para topic=variable", required=False),
               Param("level", "string", "estados | municipios | localidades | nacional (vacío = la escala usual del "
                                        "tema)", required=False),
               Param("states", "array", "estados que se quieren («Jalisco», «Colima»); vacío = todo el país",
                     required=False),
               Param("state", "string", "un estado (igual que states; para la pirámide de un estado)",
                     required=False),
               Param("colors", "string", "pastel (lo normal) | vivo | morada | clasico | wada y número o colores («wada 120», «wada verdes»)", required=False, default="pastel")],
              risk="read",
              aliases={"tema": "topic", "map": "topic", "mapa": "topic", "theme": "topic", "escala": "level",
                       "nivel": "level", "scale": "level", "estado": "state", "entidad": "state",
                       "estados": "states", "entidades": "states", "variables": "variable", "campo": "variable"})
    def make_population_map(topic=None, variable=None, level=None, states=None, state=None, colors="pastel"):
        from ..core import censo
        from ..core import marco
        from ..core import poblacion as P
        from ..core import poblacion_data as D
        from . import background
        from .source_tools import _in_thread
        if isinstance(variable, (list, tuple)):
            variable = variable[0] if variable else None
        key = topic if topic in P.TOPICS or topic == "variable" else P.topic_of(str(topic or ""))
        if variable and key in (None, "variable", "poblacion"):
            cols, _bad = censo.resolve_variables([variable])
            cols = [c for c in cols if c != "POBTOT"] or cols
            if not cols or _bad:
                raise ToolError("No reconozco la variable del Censo «%s». Dime cuál (por ejemplo «viviendas con "
                                "internet», «escolaridad», «población con discapacidad»)." % variable)
            variable = cols[0]
            if variable not in D.columns():
                raise ToolError("La variable %s no está en el Censo por estado y municipio." % variable)
            key = "variable"
            if variable in _VAR_TOPIC:             # «P3YM_HLI» = el tema de lengua indígena, con su leyenda
                key, variable = _VAR_TOPIC[variable], None
        elif key != "variable":
            variable = None
        if not key or (key == "variable" and not variable):
            raise ToolError("¿Qué mapa de población? Puedo hacer: población absoluta y relativa, crecimiento "
                            "2010-2020, pirámide de población, población urbana, lengua indígena, afromexicana, "
                            "saldo neto migratorio, población económicamente activa o cualquier variable del Censo "
                            "(viviendas con internet, escolaridad…).")
        wanted = list(states or []) if not isinstance(states, str) else [states]
        if state:
            wanted.append(state)
        cves, bad = P.state_keys(wanted)
        if bad:
            raise ToolError("No reconozco el estado «%s»." % bad[0])
        info = P.info(key, variable)
        lv = P.level_for(key, level, variable)
        if cves and not level and lv == "estados" and "municipios" in info["levels"]:
            lv = "municipios"                      # de un estado se ve por municipio
        root = _root()
        t0 = time.time()
        needs = {"tablas"}
        if key != "piramide":
            needs.add("contornos")
        if key == "crecimiento":
            needs.add("2010")
        if key == "migracion":
            needs.add("migracion")
        got = _in_thread(lambda: ensure_data(root, needs, marco._fetch, background._notify,
                                             background.cancel_requested))
        folder = _folder(root)
        place = P.place_name(cves)
        first = ["Bajé de INEGI (sólo esta vez; quedan en %s): %s." % (D.folder(root), ", ".join(got)), ""] \
            if got else []
        if key == "piramide":
            if len(cves) > 1:
                raise ToolError("Hago una pirámide a la vez: ¿de México o de qué estado?")
            st_tab, _mu = load_tables(root)
            rec = st_tab.get(cves[0] if cves else "00")
            rows = P.pyramid(rec or {})
            if not rows:
                raise ToolError("La tabla del Censo no trae los grupos de edad de %s." % (place or "México"))
            name = "Estados Unidos Mexicanos" if not cves else rec["NOMBRE"]
            path = os.path.join(folder, "piramide_%s.png" % ("nacional" if not cves else cves[0]))
            summ = P.pyramid_summary(rows)
            draw_pyramid(rows, P.title_for(key), "%s · %s habitantes" % (
                name, "{:,}".format(rec.get("POBTOT") or summ["total"])), path)
            lines = first + ["Pirámide de población 2020 de %s:" % name, "",
                             "- 0 a 14 años: %s %%; 15 a 64: %s %%; 65 y más: %s %%." % (
                                 summ["pct_young"], summ["pct_work"], summ["pct_old"]),
                             "- %s hombres por cada 100 mujeres; razón de dependencia: %s." % (
                                 summ["ratio"], summ["dependency"]),
                             "- " + summ["shape"],
                             "", "Imagen: %s" % path, "Fuente: %s." % P.SOURCE]
            return {"message": "\n".join(lines), "image": path, "files": [path],
                    "seconds": round(time.time() - t0, 1)}
        stem = "%s_%s%s" % (variable or key, lv, ("_" + "-".join(cves)) if cves else "")
        out = os.path.join(folder, stem + ".gpkg")
        _release(out)
        made, rows = _in_thread(lambda: write_layers(root, key, lv, out, cves or None, variable))
        if not rows:
            raise ToolError("No encontré datos de %s en el Censo." % (place or "México"))
        from qgis.core import QgsProject, QgsVectorLayer
        proj = QgsProject.instance()
        tree = proj.layerTreeRoot()
        title = P.title_for(key, place=place, variable=variable)
        ids = []
        alias = dict(FIELDS)
        if variable:
            alias[variable] = censo.LABEL.get(variable, variable)
            alias[info["field"]] = info["label"]
            den = censo.denominator(variable)
            if den:
                alias[den] = censo.LABEL.get(den, den)
        nat = P.read_csv(D.paths(root)["estados"]).get("00") or {}
        if key == "crecimiento":
            nat = load_tables(root)[0].get("00") or {}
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
                try:
                    values.append(float(feat[field]))
                except (TypeError, ValueError, KeyError):
                    pass
            ramp = str(colors).lower() if "wada" in str(colors or "").lower() else \
                info.get("ramp", "Reds") if str(colors or "").lower().startswith("cl") else \
                "morada" if str(colors or "").lower().startswith("morad") else \
                "vivo" if str(colors or "").lower().startswith("viv") else "pastel"
            _style(lyr, field, kind, ramp, values, center, alias.get(field, field))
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
        field = "PCT_URB" if lv == "localidades" else info.get("field")
        ranked = sorted([r for r in rows.values() if isinstance(r.get(field), (int, float))],
                        key=lambda r: r[field], reverse=True)
        unit = field.startswith(("PCT", "SALDO_PCT", "TCMA"))
        fmt = (lambda r: "%s (%s%s)" % (r["NOMBRE"] + (", " + r["ENTIDAD"] if r.get("ENTIDAD") else ""),
                                        "{:,}".format(round(r[field], 2)) if unit or isinstance(r[field], float)
                                        else "{:,}".format(round(r[field])), " %" if unit else ""))
        per = {"estados": "Mapa listo: «%s» (por estado).", "municipios": "Mapa listo: «%s» (por municipio).",
               "localidades": "Mapa listo: «%s» (por localidad)."}[lv] % title
        lines = first + [per, P.legend_note(key, lv, variable, "wada" if "wada" in ramp else not str(colors or "").lower().startswith("cl"))]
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
