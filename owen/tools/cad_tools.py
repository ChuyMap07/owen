"""Planos CAD y archivos de ArcGIS (2.57.0): abrirlos bien, no como una sola capa revuelta.

`open_cad` lee DXF, DWG y DGN y deja un GeoPackage con líneas, polígonos, puntos, bloques y textos aparte, con la capa,
el color y la elevación de cada objeto, y busca en qué coordenadas está el plano. `inspect_file` dice qué trae un archivo
sin cargarlo. Los archivos de ArcGIS los atiende arcgis_tools (se registra aquí)."""

import collections
import os
import re
import shutil
import subprocess  # nosec B404 - sólo el convertidor de DWG que ya está en el equipo o el que pidió el usuario

from qgis.core import (QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFillSymbol,
                       QgsLineSymbol, QgsMarkerSymbol, QgsPalLayerSettings, QgsProject, QgsProperty, QgsRectangle,
                       QgsRendererCategory, QgsTextFormat, QgsUnitTypes, QgsVectorLayer, QgsVectorLayerSimpleLabeling)

from ..core import arcgis_bridge, cad, settings
from .registry import RISK_EDIT, RISK_READ, Param, ToolError
from .source_tools import _in_thread

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MAX_LAYERS = 80


def base_folder():
    """Donde quedan los planos convertidos y los paquetes abiertos."""
    return settings.download_dir() or settings.system_downloads()


def free_path(folder, stem, ext):
    """Ruta sin usar: «lotes.gpkg», «lotes_2.gpkg»… (en Windows no se puede reescribir un archivo abierto)."""
    os.makedirs(folder, exist_ok=True)
    stem = re.sub(r'[<>:"/\\|?*]+', "_", stem).strip(" .") or "archivo"
    path, i = os.path.join(folder, stem + ext), 2
    while os.path.exists(path):
        path = os.path.join(folder, "%s_%d%s" % (stem, i, ext))
        i += 1
    return path


def find_file(name, project_home=""):
    """Ruta de un archivo dicho sólo por su nombre: junto al proyecto, en las descargas, el Escritorio o Documentos."""
    raw = os.path.expanduser(str(name or "").strip().strip("\"'«»"))
    raw = re.sub(r"^file:///?(?=[A-Za-z]:)", "", raw)
    if os.path.exists(raw):
        return os.path.abspath(raw)
    if os.path.dirname(raw):
        raise ToolError("No encuentro el archivo «%s». Revisa la ruta o arrástralo al chat." % raw)
    home = os.path.expanduser("~")
    roots = [project_home, settings.download_dir(), settings.system_downloads(), os.path.join(home, "Desktop"),
             os.path.join(home, "Escritorio"), os.path.join(home, "Documents"), os.path.join(home, "Documentos")]
    seen, similar = 0, []
    for root in dict.fromkeys(os.path.normpath(r) for r in roots if r and os.path.isdir(r)):
        depth0 = root.count(os.sep)
        for base, dirs, files in os.walk(root):
            for entry in files + dirs:
                if entry.lower() == raw.lower():
                    return os.path.join(base, entry)
                if re.search(r"[\s_\-]%s$" % re.escape(raw), entry, re.I):      # «plano curvas de nivel.dwg» llega como «nivel.dwg»
                    similar.append(os.path.join(base, entry))
            seen += 1
            dirs[:] = [] if base.count(os.sep) - depth0 >= 2 or seen > 3000 else \
                [d for d in dirs if not d.startswith(".") and not d.lower().endswith(".gdb")]
    if len(similar) == 1:
        return similar[0]
    if similar:
        raise ToolError("Hay varios archivos parecidos: %s. Dime cuál, con su ruta." % ", ".join("«%s»" % s for s in similar[:4]))
    raise ToolError("No encontré «%s» junto al proyecto, en Descargas, el Escritorio ni Documentos. Dime la ruta completa o "
                    "arrástralo al chat." % raw)


# ------------------------------------------------------------------ lectura (OGR puro: corre en otro hilo)
def open_quiet(path, flags, drivers):
    """gdal.OpenEx que devuelve None si no puede, aunque QGIS tenga encendidas las excepciones de GDAL."""
    from osgeo import gdal
    gdal.PushErrorHandler("CPLQuietErrorHandler")
    try:
        return gdal.OpenEx(path, flags | gdal.OF_READONLY, allowed_drivers=drivers)
    except RuntimeError:
        return None
    finally:
        gdal.PopErrorHandler()


def _open(path, blocks=True, utf8=False):
    from osgeo import gdal
    options = {"DXF_INLINE_BLOCKS": "TRUE" if blocks else "FALSE", "DXF_MERGE_BLOCK_GEOMETRIES": "FALSE",
               "DXF_ENCODING": "UTF-8" if utf8 else None}
    for key, value in options.items():
        gdal.SetThreadLocalConfigOption(key, value)
    try:
        return open_quiet(path, gdal.OF_VECTOR, ["DXF", "DGN", "CAD"])
    finally:
        for key in options:
            gdal.SetThreadLocalConfigOption(key, None)


def is_utf8(path, version):
    """Los DXF desde AutoCAD 2007 vienen en UTF-8, pero GDAL usa la página de códigos del encabezado («Ã±andÃº»)."""
    if version not in ("2007", "2010", "2013", "2018"):
        return False
    import codecs
    decoder = codecs.getincrementaldecoder("utf-8")()
    with open(path, "rb") as fh:
        try:
            for block in iter(lambda: fh.read(1 << 20), b""):
                decoder.decode(block)
            decoder.decode(b"", True)
        except UnicodeDecodeError:
            return False
    return True


def _features(path, info):
    """Un dict por objeto del plano: kind, geom (ogr), capa, tipo, texto, color, hidden, dash, angle, size, z, paper."""
    from osgeo import ogr
    utf8 = info["kind"] == "dxf" and is_utf8(path, info["version"])
    ds = _open(path, utf8=utf8)
    if ds is None:
        raise cad.CadError("No se pudo leer «%s»: el archivo está dañado o no es un plano completo." % os.path.basename(path))
    for i in range(ds.GetLayerCount()):
        lyr = ds.GetLayer(i)
        names = {lyr.GetLayerDefn().GetFieldDefn(k).GetName().lower() for k in range(lyr.GetLayerDefn().GetFieldCount())}
        for f in lyr:
            geom = f.GetGeometryRef()
            if geom is None or geom.IsEmpty():
                continue
            get = lambda n: (f.GetField(n) if n in names and f.IsFieldSetAndNotNull(n) else None)  # noqa: E731,B023
            style = cad.parse_style(f.GetStyleString())
            if info["kind"] == "dgn":
                layer = "Nivel %s" % get("level")
            else:
                layer = get("layer") or lyr.GetName()
            sub = get("subclasses") or ""
            is_text = style.get("label") or "AcDbText" in sub or "AcDbMText" in sub or "AcDbAttribute" in sub or \
                (info["kind"] != "dxf" and get("text"))
            base = {"capa": str(layer), "texto": (get("text") or style.get("text") or None) if is_text else None,
                    "sub": sub, "color": style.get("color"), "hidden": style.get("hidden", False),
                    "dash": style.get("dash", False), "angle": style.get("angle"), "size": style.get("size"),
                    "paper": bool(get("paperspace")), "handle": get("entityhandle")}
            for part in _parts(geom.Clone()):
                flat = ogr.GT_Flatten(part.GetGeometryType())
                kind = "textos" if is_text and flat == ogr.wkbPoint else {
                    ogr.wkbPoint: "puntos", ogr.wkbLineString: "lineas", ogr.wkbPolygon: "poligonos"}.get(flat)
                if kind:
                    yield dict(base, kind=kind, geom=part, z=_elevation(part))
    ds = None


def _parts(geom):
    from osgeo import ogr
    flat = ogr.GT_Flatten(geom.GetGeometryType())
    if flat in (ogr.wkbPoint, ogr.wkbLineString, ogr.wkbPolygon):
        return [geom]
    if ogr.GT_IsNonLinear(geom.GetGeometryType()):
        return _parts(geom.GetLinearGeometry())
    if flat == ogr.wkbTriangle:
        return [ogr.ForceToPolygon(geom)]
    out = []
    for i in range(geom.GetGeometryCount()):
        out += _parts(geom.GetGeometryRef(i).Clone())
    return out


def _elevation(geom):
    """Elevación si todo el objeto está a la misma altura (curvas de nivel, puntos acotados); None si no hay."""
    ring = geom.GetGeometryRef(0) if geom.GetGeometryCount() else geom
    if not ring.Is3D() or not ring.GetPointCount():
        return None
    first = ring.GetZ(0)
    if not first or any(abs(ring.GetZ(i) - first) > 1e-6 for i in range(1, ring.GetPointCount())):
        return None
    return first


def _blocks(path, info):
    """Bloques insertados (árboles, postes, mojoneras) como puntos con sus atributos. Sólo en DXF."""
    if info["kind"] != "dxf":
        return []
    ds = _open(path, blocks=False, utf8=is_utf8(path, info["version"]))
    lyr = ds.GetLayerByName("entities") if ds else None
    out = []
    if lyr is None or lyr.GetLayerDefn().GetFieldIndex("BlockName") < 0:
        return out
    paper = lyr.GetLayerDefn().GetFieldIndex("PaperSpace") >= 0
    attrs_at = lyr.GetLayerDefn().GetFieldIndex("BlockAttributes")
    for f in lyr:
        name = f.GetField("BlockName")
        geom = f.GetGeometryRef()
        if not name or geom is None or name.startswith("*") or (paper and f.GetField("PaperSpace")):
            continue
        attrs = {}
        for item in (f.GetFieldAsStringList(attrs_at) if attrs_at >= 0 else []):
            key, _sep, value = item.partition(" ")
            attrs[key] = value
        out.append({"kind": "bloques", "capa": f.GetField("Layer") or "0", "bloque": name, "angle": f.GetField("BlockAngle"),
                    "attrs": attrs, "geom": geom.Clone(), "z": _elevation(geom), "handle": f.GetField("EntityHandle")})
    return out


def read_plan(path, info):
    """Resumen del plano: conteos por capa, extensión sin objetos perdidos, papel, contornos cerrados…"""
    layers = collections.OrderedDict()
    colors, dashes, hidden = {}, {}, {}
    xs, ys, paper, closed, z = [], [], 0, 0, 0
    for f in _features(path, info):
        if f["paper"]:
            paper += 1
            continue
        c = layers.setdefault(f["capa"], collections.Counter())
        c[f["kind"]] += 1
        colors.setdefault(f["capa"], collections.Counter())[f["color"]] += 1
        dashes.setdefault(f["capa"], collections.Counter())[f["dash"]] += 1
        hidden.setdefault(f["capa"], []).append(f["hidden"])
        env = f["geom"].GetEnvelope()
        xs.append((env[0] + env[1]) / 2)
        ys.append((env[2] + env[3]) / 2)
        closed += f["kind"] == "lineas" and is_outline(f)
        z += f["z"] is not None
    return {"layers": layers, "colors": {k: cad.screen_color(v.most_common(1)[0][0]) for k, v in colors.items()},
            "dash": {k for k, v in dashes.items() if v.most_common(1)[0][0]},
            "hidden": {k for k, v in hidden.items() if all(v)}, "bbox": _core_bbox(xs, ys), "paper": paper,
            "closed": closed, "with_z": z}


def is_outline(item):
    """Contorno cerrado que puede ser un predio: polilíneas, no los círculos de los símbolos."""
    return not re.search("Circle|Ellipse|Arc", item.get("sub") or "") and _is_closed(item["geom"])


def _is_closed(geom):
    n = geom.GetPointCount()
    return n >= 4 and abs(geom.GetX(0) - geom.GetX(n - 1)) < 1e-6 and abs(geom.GetY(0) - geom.GetY(n - 1)) < 1e-6


def _core_bbox(xs, ys):
    """Extensión del grueso del dibujo: un objeto perdido en (0, 0) no debe decidir las coordenadas."""
    if not xs:
        return None

    def core(v):
        v = sorted(v)
        k = len(v) // 20
        return v[k], v[len(v) - 1 - k]
    (x0, x1), (y0, y1) = core(xs), core(ys)
    return x0, y0, x1, y1


def write_gpkg(path, info, target, only=None, closed=False, scale=1.0, srs=None):
    """Escribe las tablas lineas, poligonos, puntos, bloques y textos → {tabla: objetos, (tabla, capa): objetos}."""
    from osgeo import ogr, osr
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(target)
    ref = None
    if srs:
        ref = osr.SpatialReference()
        ref.SetFromUserInput(srs)
        ref.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    types = {"lineas": ogr.wkbLineString25D, "poligonos": ogr.wkbPolygon25D, "puntos": ogr.wkbPoint25D,
             "bloques": ogr.wkbPoint25D, "textos": ogr.wkbPoint25D}
    fields = [("capa", ogr.OFTString), ("tipo", ogr.OFTString), ("texto", ogr.OFTString), ("bloque", ogr.OFTString),
              ("color", ogr.OFTString), ("elevacion", ogr.OFTReal), ("angulo", ogr.OFTReal), ("alto_texto", ogr.OFTReal),
              ("handle", ogr.OFTString)]
    use = {"lineas": {"capa", "tipo", "color", "elevacion", "handle"}, "textos": {"capa", "texto", "color", "elevacion", "angulo",
                                                                               "alto_texto", "handle"},
           "bloques": {"capa", "bloque", "angulo", "elevacion", "handle"}}
    use["poligonos"] = use["puntos"] = use["lineas"]
    blocks = [b for b in _blocks(path, info) if only is None or b["capa"] in only]
    keys = []
    for b in blocks:
        keys += [k for k in b["attrs"] if k not in keys]
    keys, columns = keys[:60], {}
    taken = {"fid", "geom"} | {f for f, _t in fields}
    for k in keys:
        name = k if k.lower() not in taken else k + "_attr"
        while name.lower() in taken:
            name += "_"
        taken.add(name.lower())
        columns[k] = name
    out, counts = {}, collections.Counter()
    ds.StartTransaction()

    def table(kind):
        if kind not in out:
            lyr = ds.CreateLayer(kind, ref, types[kind], ["GEOMETRY_NAME=geom"])
            for name, type_ in fields:
                if name in use[kind]:
                    lyr.CreateField(ogr.FieldDefn(name, type_))
            if kind == "bloques":
                for k in keys:
                    lyr.CreateField(ogr.FieldDefn(columns[k], ogr.OFTString))
            out[kind] = lyr
        return out[kind]

    def put(item):
        kind, geom = item["kind"], item["geom"]
        if closed and kind == "lineas" and is_outline(item):
            ring = ogr.Geometry(ogr.wkbLinearRing25D if hasattr(ogr, "wkbLinearRing25D") else ogr.wkbLinearRing)
            for i in range(geom.GetPointCount()):
                ring.AddPoint(*geom.GetPoint(i))
            poly = ogr.Geometry(ogr.wkbPolygon25D)
            poly.AddGeometry(ring)
            kind, geom = "poligonos", poly
        if scale != 1.0:
            _scale(geom, scale)
        lyr = table(kind)
        row = ogr.Feature(lyr.GetLayerDefn())
        z = item.get("z")
        values = {"capa": item["capa"], "tipo": cad.entity_name(item.get("sub"), kind), "texto": item.get("texto"),
                  "bloque": item.get("bloque"), "color": item.get("color"), "elevacion": z * scale if z is not None else None,
                  "angulo": item.get("angle") or 0.0, "alto_texto": (item.get("size") or 0) * scale or None,
                  "handle": item.get("handle")}
        for name, value in values.items():
            if name in use[kind] and value is not None:
                row.SetField(name, value)
        for k, value in (item.get("attrs") or {}).items():
            if k in columns:
                row.SetField(columns[k], value)
        row.SetGeometry(geom)
        lyr.CreateFeature(row)
        counts[kind] += 1
        counts[kind, item["capa"]] += 1

    for item in _features(path, info):
        if not item["paper"] and (only is None or item["capa"] in only):
            put(item)
    for item in blocks:
        put(item)
    out.clear()
    ds.CommitTransaction()
    ds = None            # cierra el archivo
    return counts


def _scale(geom, k):
    for g in [geom] if not geom.GetGeometryCount() else [geom.GetGeometryRef(i) for i in range(geom.GetGeometryCount())]:
        for i in range(g.GetPointCount()):
            x, y, z = g.GetPoint(i)
            g.SetPoint(i, x * k, y * k, z * k)


def to_readable(path, info, workdir):
    """Un archivo que GDAL sabe leer: el mismo, o el DXF/GDB que sale de convertirlo. (ruta, info, con qué)."""
    name = os.path.basename(path)
    if info["kind"] == "dwg":
        reader = cad.find_reader(settings.data_dir())
        if reader:
            command, target = cad.convert_command(reader[0], reader[1], path, workdir)
            os.makedirs(workdir, exist_ok=True)
            env = dict(os.environ)
            try:
                run = subprocess.run(command, capture_output=True, timeout=900, creationflags=NO_WINDOW, env=env,  # nosec B603
                                     cwd=workdir)
                failure = (run.stderr or b"").decode("utf-8", "replace").strip()[-200:]
            except (OSError, subprocess.SubprocessError) as exc:
                failure = str(exc)
            if os.path.isfile(target) and os.path.getsize(target) > 200:
                return target, cad.sniff(target), {"oda": "ODA File Converter", "libredwg": "LibreDWG"}[reader[0]]
            if not info["readable"] and not arcgis_bridge.available():
                raise cad.CadError("No pude convertir «%s» (%s). Guárdalo como DXF en AutoCAD y ábrelo de nuevo." % (
                    name, failure or "el lector no dio resultado"))
    if info["readable"]:
        return path, info, None
    if arcgis_bridge.available():
        gdb = arcgis_bridge.cad_to_gdb(path, workdir)
        return gdb, {"kind": "arcgis", "version": info["version"], "readable": True, "header": {}}, "ArcGIS Pro"
    raise cad.CadError(cad.help_text(info, name))


# ------------------------------------------------------------------ herramientas
def register(qtools):
    reg = qtools.registry
    from . import arcgis_tools
    arcgis_tools.register(qtools)

    def project():
        return QgsProject.instance()

    def source_path(path):
        """Ruta del plano: un archivo, o una capa del proyecto que salió de un DXF/DWG/DGN."""
        text = str(path or "").strip()
        if not text.lower().rstrip("\"'»").endswith(cad.EXT + (".gdb",)):
            try:
                lyr = qtools.resolve_layer(text)
            except ToolError:
                lyr = None
            if lyr is not None:
                src = lyr.customProperty("owen_cad") or lyr.source().split("|")[0]
                if str(src).lower().endswith(cad.EXT) and os.path.isfile(src):
                    return src
        found = find_file(text, project().homePath())
        if os.path.isdir(found) or not found.lower().endswith(cad.EXT):
            raise ToolError("«%s» no es un plano DWG, DXF ni DGN." % os.path.basename(found))
        return found

    def map_distances(bbox, scale):
        """[(SRC, km entre el plano leído en ese SRC y las capas del proyecto)] para el SRC del proyecto y las zonas UTM."""
        wgs = QgsCoordinateReferenceSystem("EPSG:4326")
        area = QgsRectangle()
        crs = project().crs()
        options = [crs.authid()] if crs.isValid() and not crs.isGeographic() and crs.authid() != "EPSG:3857" else []
        for lyr in project().mapLayers().values():
            if not lyr.isSpatial() or not lyr.crs().isValid() or lyr.customProperty("owen_cad") or lyr.extent().isEmpty() or \
                    lyr.providerType() in ("wms", "arcgismapserver", "vectortile"):
                continue
            try:
                ext = QgsCoordinateTransform(lyr.crs(), wgs, project()).transformBoundingBox(lyr.extent())
            except Exception:  # noqa: BLE001 - extensión que no se puede transformar
                continue
            if ext.isFinite() and ext.width() < 40:
                area.combineExtentWith(ext)
                if not lyr.crs().isGeographic() and lyr.crs().authid() not in options:
                    options.append(lyr.crs().authid())
        if area.isEmpty():
            return []
        mid = area.center()
        zone = int((mid.x() + 180) // 6) + 1
        for z in (zone, zone - 1, zone + 1):
            options.append("EPSG:%d" % ((32600 if mid.y() >= 0 else 32700) + z))
        x, y = (bbox[0] + bbox[2]) / 2 * scale, (bbox[1] + bbox[3]) / 2 * scale
        out = []
        import math
        for auth in dict.fromkeys(o for o in options if o):
            try:
                p = QgsCoordinateTransform(QgsCoordinateReferenceSystem(auth), wgs, project()).transform(x, y)
            except Exception:  # noqa: BLE001 - fuera del dominio de esa proyección
                continue
            if not (math.isfinite(p.x()) and math.isfinite(p.y())):
                continue
            dx = max(area.xMinimum() - p.x(), 0, p.x() - area.xMaximum()) * 111.32 * math.cos(math.radians(p.y()))
            dy = max(area.yMinimum() - p.y(), 0, p.y() - area.yMaximum()) * 110.57
            out.append((auth, math.hypot(dx, dy)))
        return out

    def locate(path, plan, units, crs):
        """(SRC o None, explicación, factor a metros, coordenadas locales)."""
        bbox = plan["bbox"]
        scale = cad.unit_scale(units, bbox)
        if crs:
            c = QgsCoordinateReferenceSystem(str(crs))
            if not c.isValid():
                raise ToolError("No reconozco el sistema de coordenadas «%s»." % crs)
            return c, "el que me dijiste", scale, False
        prj = os.path.splitext(path)[0] + ".prj"
        if os.path.isfile(prj):
            with open(prj, encoding="utf-8", errors="replace") as fh:
                c = QgsCoordinateReferenceSystem()
                c.createFromWkt(fh.read())
            if c.isValid():
                return c, "lo dice su archivo .prj", scale, False
        if not bbox:
            return None, "", 1.0, False
        cur = project().crs()
        hint = cur.authid() if cur.isValid() and not cur.isGeographic() else None
        guess = cad.guess_crs(bbox, map_distances(bbox, scale), hint, scale)
        c = QgsCoordinateReferenceSystem(guess["crs"]) if guess["crs"] else None
        return c, guess["why"], scale, guess["local"]

    @reg.tool("inspect_file",
              "Dice qué trae un archivo de CAD (DWG, DXF, DGN) o de ArcGIS (.gdb, .lyrx, .aprx, .mapx, .mpkx, .lpkx) sin "
              "cargarlo: versión, capas, objetos, coordenadas, mapas y archivos que faltan.",
              [Param("path", "string", "ruta o nombre del archivo")], risk=RISK_READ,
              aliases={"file": "path", "archivo": "path", "ruta": "path", "layer": "path"})
    def inspect_file(path):
        if arcgis_tools.is_arcgis(path):
            return arcgis_tools.describe(qtools, path)
        src = source_path(path)
        try:
            info = cad.sniff(src)
            work = os.path.join(base_folder(), cad.FOLDER, "_convertidos")
            readable, rinfo, using = _in_thread(lambda: to_readable(src, info, work))
            if rinfo["kind"] == "arcgis":
                return arcgis_tools.describe(qtools, readable)
            plan = _in_thread(lambda: read_plan(readable, rinfo))
        except (cad.CadError, arcgis_bridge.BridgeError) as exc:
            raise ToolError(str(exc))
        units = rinfo["header"].get("$INSUNITS")
        crs, why, _scale_, local = locate(src, plan, units, None)
        lines = ["«%s»: %s, versión %s." % (os.path.basename(src), info["kind"].upper(), info["version"])]
        if using:
            lines.append("Lo leí con %s." % using)
        total = sum(sum(c.values()) for c in plan["layers"].values())
        lines.append("Objetos: %d. Capas:" % total)
        ranked = sorted(plan["layers"].items(), key=lambda kv: -sum(kv[1].values()))
        for name, c in ranked[:30]:
            lines.append("- %s: %s%s" % (name, cad.summary(c),
                                         ", apagada en el plano" if name in plan["hidden"] else ""))
        if len(ranked) > 30:
            lines.append("- y %d capas más" % (len(ranked) - 30))
        if units in cad.UNITS and units:
            lines.append("Unidades: %s." % cad.UNITS[units])
        lines.append(_where(crs, why, local))
        if plan["closed"]:
            lines.append("Contornos cerrados que pueden ser polígonos (predios, manzanas): %d." % plan["closed"])
        return {"message": "\n".join(l for l in lines if l), "cad_layers": [n for n, _c in ranked], "path": src}

    def _where(crs, why, local):
        if crs is not None:
            return "Coordenadas: %s (%s)." % (crs.authid() or crs.description(), why)
        if local:
            return ("El plano tiene coordenadas locales: no está georreferido y no va a caer en su lugar del mapa. Se puede ubicar "
                    "con Capa › Georreferenciador usando puntos conocidos.")
        return ("No sé en qué sistema de coordenadas está (%s). Dímelo, por ejemplo «el plano está en UTM 14N»." % why) if why else ""

    @reg.tool("open_cad",
              "Abre un plano de CAD (DWG de cualquier versión, DXF, DGN) y lo ordena: líneas, polígonos, puntos, bloques y textos "
              "en capas aparte, con los colores del plano, los textos rotados y la elevación en un campo. Lo guarda en "
              "GeoPackage. También ordena un plano que ya está en el proyecto.",
              [Param("path", "string", "ruta o nombre del archivo, o la capa del proyecto que viene de un plano"),
               Param("layers", "array", "sólo estas capas del plano", required=False),
               Param("split", "string", "tipo (una capa por geometría) | capas (una por cada capa del plano)", required=False,
                     default="tipo", enum=["tipo", "capas"]),
               Param("closed_to_polygons", "boolean", "convertir los contornos cerrados en polígonos (predios, manzanas)",
                     required=False, default=False),
               Param("crs", "string", "sistema de coordenadas del plano, p. ej. EPSG:32614", required=False)],
              risk=RISK_EDIT, aliases={"file": "path", "archivo": "path", "ruta": "path", "layer": "path", "capas": "layers",
                                       "src": "crs", "closed": "closed_to_polygons", "separar": "split"})
    def open_cad(path, layers=None, split="tipo", closed_to_polygons=False, crs=None):
        src = source_path(path)
        stem = os.path.splitext(os.path.basename(src))[0]
        folder = os.path.join(base_folder(), cad.FOLDER)
        try:
            info = cad.sniff(src)
            readable, rinfo, using = _in_thread(lambda: to_readable(src, info, os.path.join(folder, "_convertidos")))
            if rinfo["kind"] == "arcgis":
                return arcgis_tools.open_any(qtools, readable, layers=layers, group=stem, crs=crs)
            plan = _in_thread(lambda: read_plan(readable, rinfo))
        except (cad.CadError, arcgis_bridge.BridgeError) as exc:
            raise ToolError(str(exc))
        if not plan["layers"]:
            raise ToolError("«%s» no tiene objetos en el espacio modelo%s." % (
                os.path.basename(src), " (sólo en sus presentaciones)" if plan["paper"] else ""))
        only, missing = None, []
        if layers:
            only, missing = cad.pick_layers(list(plan["layers"]), [str(w) for w in layers])
            if not only:
                raise ToolError("El plano no tiene la capa «%s». Tiene: %s." % (
                    "», «".join(missing), ", ".join(list(plan["layers"])[:40])))
        found, why, scale, local = locate(src, plan, rinfo["header"].get("$INSUNITS"), crs)
        target = free_path(folder, stem, ".gpkg")
        wkt = found.toWkt() if found is not None else None
        counts = _in_thread(lambda: write_gpkg(readable, rinfo, target, set(only) if only else None, bool(closed_to_polygons),
                                               scale, wkt))
        if using and os.path.dirname(readable).endswith("_convertidos"):
            os.remove(readable)
        group, added = _load(target, stem, src, plan, counts, found, split, only)
        message = "Abrí el plano «%s» (%s %s): %s." % (os.path.basename(src), info["kind"].upper(), info["version"], cad.summary(counts))
        extra = ["Lo leí con %s." % using if using else "", _where(found, why, local)]
        if scale != 1.0:
            extra.append("Estaba en %s; lo pasé a metros." % cad.UNITS[rinfo["header"]["$INSUNITS"]])
        if plan["closed"] and not closed_to_polygons:
            extra.append("Contornos cerrados: %d. Si son predios o manzanas, dime «convierte los contornos cerrados del plano en "
                         "polígonos»." % plan["closed"])
        if plan["with_z"]:
            extra.append("La altura de cada objeto está en el campo «elevacion».")
        if plan["paper"]:
            extra.append("Objetos de las presentaciones que no cargué (cajetín y márgenes): %d." % plan["paper"])
        if missing:
            extra.append("No encontré estas capas: %s." % ", ".join(missing))
        extra.append("Lo guardé en %s; el plano original no cambia." % os.path.normpath(target))
        return {"message": message + "\n" + "\n".join(e for e in extra if e), "layers": added, "path": target, "group": group}

    def _load(target, stem, src, plan, counts, crs, split, only):
        root = project().layerTreeRoot()
        first = not project().mapLayers()
        group = root.insertGroup(0, stem)
        added, names = [], [n for n in plan["layers"] if only is None or n in only]

        def add(kind, title, where=None):
            uri = "%s|layername=%s" % (target, kind)
            if where is not None:      # en la ruta y no con setSubsetString: en QGIS 4 eso deja sin leer la capa siguiente
                uri += "|subset=\"capa\" = '%s'" % where.replace("'", "''")
            lyr = QgsVectorLayer(uri, title, "ogr")
            if not lyr.isValid():
                raise ToolError("QGIS no pudo abrir el resultado «%s»." % title)
            # Sin SRC conocido queda vacío: con GDAL anterior a 3.8, un GeoPackage sin SRC abre como «Undefined Cartesian SRS».
            lyr.setCrs(crs if crs is not None else QgsCoordinateReferenceSystem())
            lyr.setCustomProperty("owen_cad", src)
            _style(lyr, kind, [where] if where is not None else [n for n in names if counts[kind, n]], plan)
            project().addMapLayer(lyr, False)
            node = group.insertLayer(0, lyr)
            if where is not None and where in plan["hidden"]:
                node.setItemVisibilityChecked(False)
            qtools.mark_result(lyr)
            added.append(lyr)

        if split == "capas" and sum(isinstance(k, tuple) for k in counts) <= MAX_LAYERS:
            for kind in cad.KINDS:
                if counts[kind]:
                    for name in (n for n in names if counts[kind, n]):
                        add(kind, "%s (%s)" % (name, cad.KIND_LABELS[kind]), name)
        else:
            for kind in cad.KINDS:
                if counts[kind]:
                    add(kind, "%s · %s" % (stem, cad.KIND_LABELS[kind]))
        ids = [l.id() for l in added]

        def undo():
            project().removeMapLayers([i for i in ids if project().mapLayer(i) is not None])
            g = project().layerTreeRoot().findGroup(stem)
            if g is not None and not g.children():
                g.parent().removeChildNode(g)
        qtools._push_undo("plano '%s'" % stem, undo)
        if first and crs is not None:
            project().setCrs(crs)
        if added:
            ext = QgsRectangle()
            for l in added:
                ext.combineExtentWith(l.extent())
            if plan["bbox"] and counts:
                qtools._canvas_extent_for(added[0], ext)
        return group.name(), [l.name() for l in added]

    @reg.tool("install_dwg_reader",
              "Descarga e instala LibreDWG, el lector libre para abrir DWG de AutoCAD 2004 a 2018 (una sola vez, sólo Windows).",
              [], risk=RISK_EDIT)
    def install_dwg_reader():
        have = cad.find_reader(settings.data_dir())
        if have:
            return {"message": "Ya tienes un lector de DWG (%s): dime qué plano abro." % (
                "ODA File Converter" if have[0] == "oda" else "LibreDWG")}
        if os.name != "nt":
            raise ToolError("En este sistema instala LibreDWG desde tu gestor de paquetes (el programa se llama dwg2dxf) y vuelve a "
                            "pedirme el plano.")
        from ..installer import manager
        from .background import _notify, cancel_requested
        root = os.path.join(settings.data_dir(), "lector_dwg")

        def progress(label, done, total):
            box["pct"] = 100.0 * done / total if total else 0.0

        box = {"pct": 0.0}

        def work():
            asset = cad.pick_reader_asset(manager._get_json(cad.READER_API))
            if asset is None:
                raise manager.InstallError("no encontré el paquete para Windows en la página de LibreDWG")
            archive = os.path.join(settings.data_dir(), "downloads", asset["name"])
            manager.download(asset["browser_download_url"], archive, progress, cancel_requested,
                             asset["digest"].split(":", 1)[1], "LibreDWG")
            return archive
        _notify(0, "LibreDWG")
        try:
            archive = _in_thread(work)
        except Exception as exc:  # noqa: BLE001
            raise ToolError("No pude descargar el lector de DWG: %s." % exc)
        import zipfile
        shutil.rmtree(root, ignore_errors=True)
        with zipfile.ZipFile(archive) as zf:
            for entry in zf.infolist():
                if not manager._inside(root, os.path.join(root, entry.filename)):
                    raise ToolError("El paquete de LibreDWG trae rutas no válidas; no lo instalé.")
            zf.extractall(root)
        os.remove(archive)
        if not cad.find_reader(settings.data_dir()):
            raise ToolError("El paquete de LibreDWG no trae el programa dwg2dxf.")
        return {"message": "Listo, ya puedo abrir planos DWG de cualquier versión. Dime cuál abro."}


def _style(lyr, kind, names, plan):
    """Colores del plano por capa; los textos se ven como etiquetas con su giro y su tamaño en el terreno."""
    units = getattr(QgsUnitTypes, "RenderMapUnits", None)
    if kind == "textos":
        sym = QgsMarkerSymbol.createSimple({"name": "circle", "size": "0", "outline_style": "no", "color": "0,0,0,0"})
        from qgis.core import QgsSingleSymbolRenderer
        lyr.setRenderer(QgsSingleSymbolRenderer(sym))
        s = QgsPalLayerSettings()
        s.fieldName = "texto"
        fmt = QgsTextFormat()
        fmt.setSize(2.5)
        fmt.setSizeUnit(units if units is not None else fmt.sizeUnit())
        s.setFormat(fmt)
        over = getattr(QgsPalLayerSettings, "Placement", QgsPalLayerSettings).OverPoint
        s.placement = over
        holder = QgsPalLayerSettings if hasattr(QgsPalLayerSettings, "QuadrantAboveRight") else QgsPalLayerSettings.QuadrantPosition
        quad = holder.QuadrantAboveRight
        try:
            s.quadOffset = quad
        except AttributeError:
            s.pointSettings().setQuadrant(quad)
        props = s.dataDefinedProperties()
        P = getattr(QgsPalLayerSettings, "Property", QgsPalLayerSettings)
        props.setProperty(P.Size, QgsProperty.fromExpression("coalesce(\"alto_texto\", 2.5)"))
        props.setProperty(P.LabelRotation, QgsProperty.fromExpression("-\"angulo\""))
        cases = " ".join("WHEN '%s' THEN '%s'" % (n.replace("'", "''"), plan["colors"].get(n, "#333333")) for n in names[:200])
        if cases:
            props.setProperty(P.Color, QgsProperty.fromExpression("CASE \"capa\" %s ELSE '#333333' END" % cases))
        s.setDataDefinedProperties(props)
        lyr.setLabeling(QgsVectorLayerSimpleLabeling(s))
        lyr.setLabelsEnabled(True)
        return
    cats = []
    for name in names:
        color = plan["colors"].get(name, "#4a4a4a")
        if kind == "lineas":
            sym = QgsLineSymbol.createSimple({"line_color": color, "line_width": "0.3",
                                              "line_style": "dash dot" if name in plan["dash"] else "solid"})
        elif kind == "poligonos":
            rgb = ",".join(str(int(color[i:i + 2], 16)) for i in (1, 3, 5))
            sym = QgsFillSymbol.createSimple({"color": rgb + ",60", "outline_color": color, "outline_width": "0.3"})
        else:
            sym = QgsMarkerSymbol.createSimple({"name": "cross2" if kind == "bloques" else "circle", "color": color,
                                                "outline_color": color, "size": "1.8"})
        cats.append(QgsRendererCategory(name, sym, name, name not in plan["hidden"]))
    lyr.setRenderer(QgsCategorizedSymbolRenderer("capa", cats))
