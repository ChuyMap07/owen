"""Fuente de datos: Censo de Población y Vivienda de INEGI unido al Marco Geoestadístico (B3).

- download_census: baja los resultados del Censo de un estado (ITER para municipios y localidades, AGEB y manzana
  urbana para AGEB y manzanas), saca las variables pedidas, calcula porcentajes y densidad, y las une por CVEGEO a
  la capa del Marco Geoestadístico (si falta el Marco de ese estado, lo baja). Resultado: GPKG en
  `INEGI_Censo/<censo>/<CVE>_<Estado>/` y una capa con coropletas lista para un mapa temático.
- list_census_downloads: qué estados y niveles del Censo ya están en la carpeta.

Todo lo pesado (red, lectura del CSV, escritura del GPKG con OGR) va en otro hilo: QGIS no se congela.
"""

import hashlib
import os
import time

from .registry import Param, ToolError

MAX_STATES = 4


def _root():
    from .source_tools import ask_download_dir
    root = ask_download_dir()
    if not root:
        raise ToolError("No descargué nada: falta elegir la carpeta de descargas.")
    return os.path.normpath(root)


def _states(states):
    from ..core import marco
    if not states:
        return []
    if isinstance(states, str):
        states = [states]
    out, unknown = [], []
    for s in states:
        s = str(s).strip()
        if not s:
            continue
        found = [s.zfill(2)] if s.isdigit() and marco.state(s) else marco.states_in(s)
        if found:
            out += [c for c in found if c not in out and c != "00"]
        else:
            unknown.append(s)
    if unknown and not out:
        raise ToolError("No reconozco el estado «%s». Escríbelo como en el mapa (p. ej. «Nuevo León», "
                        "«Estado de México», «CDMX»)." % ", ".join(unknown))
    return out


def _level(level):
    from ..core import censo
    if not level:
        return "municipios"
    key = str(level).strip().lower()
    if key in censo.LEVELS:
        return key
    got = censo.level_of(key)
    if not got:
        raise ToolError("Nivel «%s» desconocido: usa municipios, localidades, ageb o manzanas." % level)
    return got


def _text(value):
    """Texto seguro para OGR: los SHP de INEGI vienen en Latin-1 y sin .cpg algunos (bytes o sustitutos)."""
    if value is None:
        return ""
    if isinstance(value, bytes):
        raw = value
    else:
        try:
            str(value).encode("utf-8")
            return str(value)
        except UnicodeEncodeError:
            raw = str(value).encode("utf-8", "surrogateescape")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def join_to_gpkg(shps, table, cols, out, layer, level):
    """Une la tabla del Censo a las capas del Marco (por CVEGEO) y escribe un GPKG. Sólo OGR: va en otro hilo.

    shps = [ruta SHP, …] (localidades: polígonos y puntos rurales → dos capas «<layer>» y «<layer>_puntos»).
    Devuelve [(capa, total, unidas)].
    """
    from osgeo import ogr, osr
    from ..core import censo
    n = censo.KEY_LEN[level]
    pcts = [c for c in cols if censo.denominator(c) and c in cols]
    if os.path.exists(out):
        os.remove(out)
    drv = ogr.GetDriverByName("GPKG")
    ds = drv.CreateDataSource(out)
    if ds is None:
        raise ToolError("No pude crear %s (¿está abierto en otro programa?)." % out)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(6372)
    try:
        srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    except AttributeError:
        pass
    result = []
    for k, shp in enumerate(shps):
        src = ogr.Open(shp)
        if src is None:
            continue
        sl = src.GetLayer()
        gtype = ogr.GT_Flatten(sl.GetGeomType())
        poly = gtype in (ogr.wkbPolygon, ogr.wkbMultiPolygon)
        name = layer if k == 0 else layer + "_puntos"
        ol = ds.CreateLayer(name, srs, ogr.wkbMultiPolygon if poly else gtype, options=["SPATIAL_INDEX=YES"])
        ol.CreateField(ogr.FieldDefn("CVEGEO", ogr.OFTString))
        ol.CreateField(ogr.FieldDefn("NOMBRE", ogr.OFTString))
        for c in cols:
            ol.CreateField(ogr.FieldDefn(c, ogr.OFTReal if c in censo.FLOATS else ogr.OFTInteger64))
        for c in pcts:
            ol.CreateField(ogr.FieldDefn("PCT_" + c, ogr.OFTReal))
        if poly:
            ol.CreateField(ogr.FieldDefn("AREA_KM2", ogr.OFTReal))
            ol.CreateField(ogr.FieldDefn("DENS", ogr.OFTReal))
        defn = ol.GetLayerDefn()
        has_nom = sl.GetLayerDefn().GetFieldIndex("NOMGEO") >= 0
        total = matched = 0
        ds.StartTransaction()
        for f in sl:
            geo = f.GetField("CVEGEO")
            g = f.GetGeometryRef()
            if not geo or g is None:
                continue
            total += 1
            key = str(geo)[:n]
            rec = table.get(key)
            nf = ogr.Feature(defn)
            nf.SetField("CVEGEO", key)
            nom = f.GetField("NOMGEO") if has_nom else None
            nf.SetField("NOMBRE", _text(nom) or (rec or {}).get("NOMBRE") or "")
            gg = g.Clone()
            if poly:
                gg = ogr.ForceToMultiPolygon(gg)
            nf.SetGeometry(gg)
            if rec is not None:
                matched += 1
                for c in cols:
                    if rec.get(c) is not None:
                        nf.SetField(c, rec[c])
                for c in pcts:
                    v = censo.percent(rec, c)
                    if v is not None:
                        nf.SetField("PCT_" + c, v)
            if poly:
                km2 = g.GetArea() / 1e6
                nf.SetField("AREA_KM2", round(km2, 4))
                if rec is not None and rec.get("POBTOT") is not None and km2 > 0:
                    nf.SetField("DENS", round(rec["POBTOT"] / km2, 2))
            ol.CreateFeature(nf)
        ds.CommitTransaction()
        result.append((name, total, matched))
        src = None
    ds = None
    return result


def register(qtools):
    reg = qtools.registry

    @reg.tool("download_census_country", "Mapa de población censada por nivel en Brasil, Chile o Colombia.",
              [Param("country", "string", "ISO del país", enum=["br", "cl", "co"]),
               Param("level", "string", "estados, municipios, sectores de Brasil, regiones, comunas, zonas, departamentos o manzanas"),
               Param("code", "string", "código territorial de la unidad superior", required=False),
               Param("variable", "string", "poblacion, hombres, mujeres, viviendas, area o densidad según el país",
                     required=False, default="poblacion"),
               Param("load", "boolean", "cargar y colorear", required=False, default=True)])
    def download_census_country(country, level, code=None, variable="poblacion", load=True):
        import json
        from pathlib import Path
        from tempfile import mkdtemp
        from qgis.core import QgsProject, QgsVectorLayer
        from ..core import census_world as world
        from .source_tools import _in_thread
        root = _root()
        try:
            geo = _in_thread(lambda: world.download(country, level, code, variable))
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise ToolError("No pude descargar el censo. %s" % exc)
        folder = Path(mkdtemp(dir=root, prefix="Censo_%s_" % country))
        path = folder/(level+".geojson")
        path.write_text(json.dumps(geo, ensure_ascii=False), encoding="utf-8")
        credit = world.CREDIT[country]
        source = {"br": world.IBGE, "cl": world.CHILE, "co": world.DANE.rsplit("/", 1)[0]}[country]
        if country == "br" and level == "sectores":
            credit = "IBGE · Censo 2022 · Agregados por setores"
            source = world.SECTORS_WFS+"\n"+world.SECTORS_ZIP+"\nV0001 personas, V0002 viviendas, área en km², densidad en personas/km²."
        title = "%s · %s · %s" % (credit, level, variable)
        (folder/"LEEME.txt").write_text(title+"\n"+source+
                                         "\nLos valores ausentes no equivalen a cero. Límites de referencia.",
                                         encoding="utf-8")
        layers = []
        if load:
            from qgis.core import QgsFillSymbol, QgsGraduatedSymbolRenderer, QgsRendererRange
            layer = QgsVectorLayer(str(path), title, "ogr")
            if not layer.isValid():
                raise ToolError("No pude cargar la capa de censo.")
            vals = [f["properties"][variable] for f in geo["features"] if f["properties"][variable] is not None]
            lo, hi = min(vals), max(vals)
            colors = ["#eff3ff", "#bdd7e7", "#6baed6", "#3182bd", "#08519c"] if lo != hi else ["#3182bd"]
            ranges = []
            for i, color in enumerate(colors):
                a = lo+(hi-lo)*i/len(colors)
                b = lo+(hi-lo)*(i+1)/len(colors)
                sym = QgsFillSymbol.createSimple({"color": color, "outline_color": "#666666"})
                ranges.append(QgsRendererRange(a, b, sym, "%g – %g" % (a, b)))
            layer.setRenderer(QgsGraduatedSymbolRenderer(variable, ranges))
            QgsProject.instance().addMapLayer(layer)
            qtools.mark_result(layer)
            qtools._push_undo(title, lambda lid=layer.id(): QgsProject.instance().removeMapLayer(lid))
            layers.append(title)
        missing = sum(1 for f in geo["features"] if f["properties"][variable] is None)
        return {"message": "%s · %d polígonos, %d sin dato. %s" % (title, len(geo["features"]), missing, path),
                "layers": layers, "path": str(path), "count": len(geo["features"])}

    def _marco_folder(cve, root, level):
        """Carpeta del Marco del estado (la más reciente); si no está, la baja sin cargarla."""
        from ..core import marco, censo
        have = [d for d in marco.downloaded(root) if d["cve"] == cve]
        have.sort(key=lambda d: d["time"], reverse=True)
        for d in have:
            if marco.layer_file(d["folder"], cve, censo.MARCO_LEVELS[level][0]):
                return d["folder"], False
        res = reg.execute("download_marco_geo", {"states": [cve], "levels": censo.MARCO_LEVELS[level],
                                                 "load": False})
        folders = res.get("folders") or []
        if not folders:
            raise ToolError("No pude bajar el Marco Geoestadístico de %s (lo necesito para dibujar el Censo)."
                            % marco.state(cve)["short"])
        return folders[0], True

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

    def _load(path, layers, cols, level, title, style_cols):
        from qgis.core import QgsProject, QgsVectorLayer
        from ..core import censo
        proj = QgsProject.instance()
        tree = proj.layerTreeRoot()
        out = []
        for k, (lname, _t, _m) in enumerate(layers):
            name = title if k == 0 else title + " (puntos rurales)"
            for node in tree.findLayers():           # la misma capa de una vez anterior: se reemplaza
                if node.name() == name and node.layer() is not None and \
                        os.path.normcase(node.layer().source().split("|")[0]) == os.path.normcase(path):
                    proj.removeMapLayer(node.layerId())
            lyr = QgsVectorLayer("%s|layername=%s" % (path, lname), name, "ogr")
            if not lyr.isValid():
                continue
            fields = lyr.fields()
            for c in cols:
                i = fields.indexOf(c)
                if i >= 0:
                    lyr.setFieldAlias(i, censo.LABEL.get(c, c))
                j = fields.indexOf("PCT_" + c)
                if j >= 0:
                    lyr.setFieldAlias(j, "% " + censo.LABEL.get(c, c))
            for f, alias in (("DENS", "Densidad (hab/km²)"), ("AREA_KM2", "Superficie (km²)")):
                i = fields.indexOf(f)
                if i >= 0:
                    lyr.setFieldAlias(i, alias)
            proj.addMapLayer(lyr, False)
            tree.insertLayer(0, lyr)
            lid = lyr.id()
            qtools._push_undo("capa '%s'" % name, lambda lid=lid: QgsProject.instance().removeMapLayer(lid))
            poly = lyr.geometryType() in (2,) or str(lyr.geometryType()).endswith("Polygon")
            field = censo.style_field(style_cols, polygons=poly)
            if fields.indexOf(field) < 0:
                field = "POBTOT"
            lyr.setCustomProperty("owen_auto_field", field)         # colores de Owen: un dashboard puede cambiarlos
            try:
                reg.execute("set_graduated_style", {"layer": lid, "field": field, "classes": 5,
                                                    "method": "jenks", "ramp": "YlOrRd"})
            except Exception:  # noqa: BLE001 - sin clases (todo vacío): se queda el estilo sencillo
                pass
            out.append((lid, name, field))
        return out

    @reg.tool("download_census",
              "Descarga de INEGI los resultados del Censo de Población y Vivienda más reciente con datos por área "
              "(2020) de un estado y los une al Marco Geoestadístico para hacer mapas: por municipio, localidad, "
              "AGEB urbana o manzana. Variables por nombre (población, mujeres, 65 y más, indígena, escolaridad, "
              "desocupados, viviendas sin agua/drenaje/electricidad, con internet…); calcula porcentajes (PCT_) y "
              "densidad (DENS) y colorea la capa (coropletas). Si falta el Marco de ese estado, lo baja.",
              [Param("states", "array", "estados por nombre o clave («Colima», «Nuevo León», «06»); hasta 4"),
               Param("level", "string", "municipios, localidades, ageb o manzanas", required=False,
                     default="municipios"),
               Param("variables", "array", "variables por nombre o clave del Censo (POBTOT, P3YM_HLI…); vacío = "
                                           "las principales", required=False),
               Param("load", "boolean", "cargar la capa al mapa", required=False, default=True)],
              risk="read",
              aliases={"estado": "states", "estados": "states", "state": "states", "entidad": "states",
                       "nivel": "level", "levels": "level", "niveles": "level", "variable": "variables",
                       "vars": "variables", "indicadores": "variables", "themes": "variables",
                       "codes": "states", "cargar": "load"})
    def download_census(states=None, level="municipios", variables=None, load=True):
        from ..core import censo, marco
        from . import background
        from .source_tools import _in_thread
        cves = _states(states)
        if not cves:
            raise ToolError("¿De qué estado? El Censo se baja por estado (p. ej. «población por municipio de "
                            "Colima»).")
        if len(cves) > MAX_STATES:
            raise ToolError("Son %d estados; pídeme hasta %d a la vez." % (len(cves), MAX_STATES))
        lv = _level(level if not isinstance(level, list) else (level[0] if level else None))
        cols, unknown = censo.resolve_variables(variables)
        read_cols = cols + censo.helpers(cols)
        census = censo.CENSUSES[0]
        root = _root()
        t0 = time.time()
        per = {"municipios": "%s de INEGI, por municipio.", "localidades": "%s de INEGI, por localidad.",
               "ageb": "%s de INEGI, por AGEB urbana.", "manzanas": "%s de INEGI, por manzana."}[lv]
        lines = [per % census["title"]]
        loaded, errors, outs = [], [], []
        for k, cve in enumerate(cves):
            st = marco.state(cve)
            base, span = 5 + 85.0 * k / len(cves), 85.0 / len(cves)
            folder = censo.folder_for(root, census, cve)
            os.makedirs(folder, exist_ok=True)
            url = censo.url_for(census, lv, cve)
            zpath = censo.zip_path(root, census, lv, cve)
            already = os.path.exists(zpath) and os.path.getsize(zpath) > 0
            if not already:
                def prog(got, total, base=base, span=span, name=st["short"]):
                    background._notify(base + span * 0.5 * (got / float(total) if total else 0.5),
                                       "Bajo el Censo de %s (%.1f MB)…" % (name, got / 1048576.0))
                background._notify(base, "Bajo el Censo de %s…" % st["short"])
                part = zpath + ".part"
                try:
                    _in_thread(lambda: marco._fetch(url, part, progress=prog,
                                                    cancelled=background.cancel_requested))
                    os.replace(part, zpath)
                except marco.inegi.Cancelled:
                    errors.append("Detenido antes de terminar %s." % st["short"])
                    break
                except (OSError, marco.MarcoError) as exc:
                    errors.append("%s: no pude bajar el Censo (%s)." % (st["short"], exc))
                    continue
                with open(os.path.join(folder, censo.README), "w", encoding="utf-8") as fh:
                    fh.write(censo.readme_text(census, cve, lv, url, folder))
            background._notify(base + span * 0.5, "Leo los datos del Censo de %s…" % st["short"])
            try:
                table, missing = _in_thread(lambda: censo.read_table(zpath, lv, read_cols))
            except Exception as exc:  # noqa: BLE001 - ZIP dañado: se borra para bajarlo otra vez
                try:
                    os.remove(zpath)
                except OSError:
                    pass
                errors.append("%s: el archivo del Censo estaba dañado (%s); pídemelo de nuevo." % (st["short"], exc))
                continue
            background._notify(base + span * 0.6, "Busco el Marco Geoestadístico de %s…" % st["short"])
            try:
                mfolder, mnew = _marco_folder(cve, root, lv)
            except ToolError as exc:
                errors.append(str(exc))
                continue
            shps = [marco.layer_file(mfolder, cve, m) for m in censo.MARCO_LEVELS[lv]]
            shps = [s for s in shps if s]
            if not shps:
                errors.append("%s: el Marco descargado no trae %s." % (st["short"], lv))
                continue
            use = [c for c in read_cols if c not in missing]
            tag = hashlib.md5(",".join(use).encode(), usedforsecurity=False).hexdigest()[:6]
            out = os.path.join(folder, "censo_%s_%s.gpkg" % (lv, tag))
            background._notify(base + span * 0.7, "Uno el Censo al mapa de %s…" % st["short"])
            _release(out)          # una capa abierta de una vez anterior bloquea el archivo en Windows
            try:
                res = _in_thread(lambda: join_to_gpkg(shps, table, use, out, "censo_" + lv, lv))
            except Exception as exc:  # noqa: BLE001
                errors.append("%s: no pude escribir la capa (%s)." % (st["short"], exc))
                continue
            outs.append(out)
            total = sum(t for _n, t, _m in res)
            matched = sum(m for _n, _t, m in res)
            line = "- %s: %d de %d áreas tienen datos del Censo." % (st["short"], matched, total)
            if total - matched:
                line += " Las que no tienen datos son áreas nuevas del Marco o sin población."
            if mnew:
                line += " También bajé su Marco Geoestadístico."
            lines.append(line + " Archivo: %s" % out)
            shown = [c for c in cols if c not in missing]
            if str(load).lower() not in ("false", "0", "no"):
                title = censo.layer_name(lv, st["short"], census)
                loaded += _load(out, res, shown, lv, title, shown if variables else ["POBTOT"])
            lost = [c for c in missing if c in cols]
            if lost:
                lines.append("Este archivo no trae: %s." % ", ".join(censo.LABEL.get(c, c) for c in lost))
        if not outs:
            raise ToolError(" ".join(errors) or "No pude preparar el Censo.")
        for _i, name, field in loaded:
            if field == "DENS":
                lines.append("En el mapa: «%s», coloreada por densidad de población (hab/km²)." % name)
            else:
                what = ("% " + censo.LABEL.get(field[4:], field)) if field.startswith("PCT_") \
                    else censo.LABEL.get(field, field)
                lines.append("En el mapa: «%s», coloreada por %s." % (name, what))
        lines.append("Variables: %s." % ", ".join(censo.LABEL.get(c, c) for c in cols))
        if unknown:
            lines.append("No reconocí: %s (dime, p. ej., «viviendas con internet» o la clave del Censo)."
                         % ", ".join(unknown))
        lines += ["- " + e for e in errors]
        lines.append("Valores «*» (confidenciales) quedan vacíos. Fuente: INEGI, %s." % census["title"])
        return {"message": "\n".join(l for l in lines if l), "layers": [i for i, _n, _f in loaded],
                "files": outs, "seconds": round(time.time() - t0, 1)}

    @reg.tool("list_census_downloads",
              "Lista los estados del Censo de INEGI que ya están en la carpeta de descargas y sus niveles.", [],
              risk="read")
    def list_census_downloads():
        from ..core import censo, settings
        root = settings.download_dir()
        got = censo.downloaded(root) if root else []
        if not got:
            return {"message": "Todavía no hay datos del Censo en tu carpeta de descargas. Pídeme, p. ej., "
                               "«población por municipio de Colima».", "states": []}
        lines = ["Censo descargado (%s):" % os.path.join(root, censo.FOLDER), ""]
        lines += ["- **%s** (%s): %s" % (d["name"], d["census"], ", ".join(d["levels"])) for d in got]
        return {"message": "\n".join(lines), "states": [d["cve"] for d in got]}

    return reg
