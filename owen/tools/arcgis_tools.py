"""Archivos de ArcGIS Pro (2.51.0): geodatabases (.gdb), capas (.lyrx), mapas (.mapx), proyectos (.aprx) y paquetes
(.lpkx, .mpkx…). Las capas se abren desde sus datos originales, sólo para leer, con la simbología de ArcGIS."""

import os
import re
import shutil
import subprocess  # nosec B404 - sólo 7-Zip o tar del equipo para abrir paquetes

from qgis.core import QgsCoordinateReferenceSystem, QgsProject, QgsRasterLayer, QgsRectangle, QgsVectorLayer

from ..core import arcgis as cim
from ..core import arcgis_bridge, cad
from .registry import RISK_EDIT, Param, ToolError
from .source_tools import _in_thread

SYSTEM = ("gdb_", "sde_")
MAX_TABLES = 80


def is_arcgis(path):
    ext = cim.extension(cim.normalize_path(str(path or "").strip().strip("\"'«»")))
    return ext in cim.EXT or ext in cim.UNREADABLE


def _project():
    return QgsProject.instance()


def _find(path):
    from .cad_tools import find_file
    found = cim.normalize_path(find_file(path, _project().homePath()))
    ext = cim.extension(found)
    if ext in cim.UNREADABLE:
        raise ToolError(cim.UNREADABLE[ext])
    if ext not in cim.EXT:
        raise ToolError("«%s» no es un archivo de ArcGIS que conozca." % os.path.basename(found))
    return found


# ------------------------------------------------------------------ geodatabases
def database(path):
    """{"path", "tables": [{"name", "geometry", "count", "crs", "dataset"}], "rasters": [(nombre, uri)], "relations": […]}."""
    from osgeo import gdal, ogr
    ext = cim.extension(path)
    from .cad_tools import open_quiet
    ds = open_quiet(path, gdal.OF_VECTOR, ["PGeo", "MDB", "ODBC"] if ext == ".mdb" else ["OpenFileGDB"])
    out = {"path": path, "tables": [], "rasters": [], "relations": [], "hidden": 0}
    if ds is not None:
        where = {}
        try:
            root = ds.GetRootGroup()
            for g in (root.GetGroupNames() or []) if root else []:
                for name in root.OpenGroup(g).GetVectorLayerNames() or []:
                    where[name] = g
        except (AttributeError, RuntimeError):
            pass
        for i in range(ds.GetLayerCount()):
            lyr = ds.GetLayer(i)
            name = lyr.GetName()
            if name.lower().startswith(SYSTEM):
                continue
            if name.upper().endswith(("__ATTACH", "__ATTACHREL")):
                out["hidden"] += 1
                continue
            kind = lyr.GetGeomType()
            ref = lyr.GetSpatialRef()
            defn, codes = lyr.GetLayerDefn(), {}
            for k in range(defn.GetFieldCount()):
                fd = defn.GetFieldDefn(k)
                domain = ds.GetFieldDomain(fd.GetDomainName()) if hasattr(fd, "GetDomainName") and fd.GetDomainName() else None
                if domain is not None and domain.GetDomainType() == ogr.OFDT_CODED:
                    codes[fd.GetName()] = {str(c): str(v if v is not None else c) for c, v in domain.GetEnumeration().items()}
            out["tables"].append({"name": name, "geometry": None if kind == ogr.wkbNone else ogr.GeometryTypeToName(ogr.GT_Flatten(kind)),
                                  "count": lyr.GetFeatureCount(), "crs": ref.GetName() if ref else "", "dataset": where.get(name),
                                  "codes": codes})
        for name in (ds.GetRelationshipNames() or []) if hasattr(ds, "GetRelationshipNames") else []:
            r = ds.GetRelationship(name)
            if r and r.GetLeftTableFields() and r.GetRightTableFields() and not r.GetMappingTableName():
                out["relations"].append((name, r.GetLeftTableName(), r.GetLeftTableFields()[0], r.GetRightTableName(),
                                         r.GetRightTableFields()[0]))
        ds = None
    if ext in (".gdb", ".gdb.zip"):
        rs = open_quiet(path, gdal.OF_RASTER, ["OpenFileGDB"])
        if rs is not None:
            subs = rs.GetSubDatasets()
            if subs:
                out["rasters"] = [(re.split(r"[:\"]", uri)[-1], uri) for uri, _d in subs]
            elif rs.RasterCount:
                out["rasters"] = [(os.path.splitext(os.path.basename(path))[0], path)]
    return out


def _read_database(path):
    """(resumen, con qué se leyó). Las personales y móviles pasan por ArcGIS Pro si GDAL no puede."""
    data = _in_thread(lambda: database(path)) if cim.extension(path) != ".geodatabase" else None
    if data and (data["tables"] or data["rasters"]):
        return data, None
    ext = cim.extension(path)
    if ext in (".mdb", ".geodatabase"):
        if arcgis_bridge.available():
            from .cad_tools import base_folder
            try:
                gdb = _in_thread(lambda: arcgis_bridge.workspace_to_gdb(path, os.path.join(base_folder(), cim.FOLDER)))
            except arcgis_bridge.BridgeError as exc:
                raise ToolError(str(exc))
            return _in_thread(lambda: database(gdb)), "ArcGIS Pro"
        raise ToolError("QGIS no puede leer %s. En ArcGIS Pro exporta sus capas a una geodatabase de archivos (.gdb) o a GeoPackage." % (
            "esta geodatabase personal (.mdb) sin el controlador de Access" if ext == ".mdb" else
            "las geodatabases móviles (.geodatabase)"))
    raise ToolError("«%s» está vacía, incompleta o en un formato comprimido que QGIS no lee. Copia la carpeta .gdb completa, con todos "
                    "sus archivos." % os.path.basename(path))


def _domains(lyr, codes):
    """Los dominios de la geodatabase: en la tabla se lee «Agrícola» y no 1 (QGIS no los toma solo)."""
    from qgis.core import QgsEditorWidgetSetup
    for field, values in (codes or {}).items():
        i = lyr.fields().indexOf(field)
        if i >= 0 and values:
            lyr.setEditorWidgetSetup(i, QgsEditorWidgetSetup("ValueMap", {"map": [{v: c} for c, v in values.items()]}))


def _vector(path, table, title, where=""):
    options = QgsVectorLayer.LayerOptions()
    if hasattr(options, "forceReadOnly"):
        options.forceReadOnly = True
    lyr = QgsVectorLayer("%s|layername=%s%s" % (path, table, ("|subset=" + where) if where else ""), title, "ogr", options)
    if lyr.isValid():
        lyr.setReadOnly(True)
    return lyr


# ------------------------------------------------------------------ paquetes
def unpack(path):
    """Carpeta con el paquete abierto (se reutiliza si ya se abrió)."""
    from .cad_tools import base_folder
    stem = re.sub(r'[<>:"/\\|?*]+', "_", os.path.splitext(os.path.basename(path))[0])
    out = os.path.join(base_folder(), cim.FOLDER, stem)
    if os.path.isdir(out) and cim.main_document(out) and os.path.getmtime(out) >= os.path.getmtime(path):
        return out
    base, i = out, 2
    while os.path.exists(out):
        out = "%s_%d" % (base, i)
        i += 1
    kind = cim.package_kind(path)
    if kind is None:
        raise cim.ArcgisError("«%s» no es un paquete de ArcGIS o está dañado." % os.path.basename(path))
    os.makedirs(out)
    if kind == "zip":
        import zipfile
        with zipfile.ZipFile(path) as zf:
            for name in zf.namelist():
                _inside(out, name)
            zf.extractall(out)
        return out
    for way in (_seven_gdal, _seven_exe):
        if way(path, out):
            os.utime(out)
            return out
    shutil.rmtree(out, ignore_errors=True)
    raise cim.ArcgisError("«%s» viene comprimido en 7-Zip y este equipo no tiene con qué abrirlo. Instala 7-Zip (gratis), extrae el "
                          "paquete en una carpeta y dame el .aprx, .mapx o .lyrx de adentro." % os.path.basename(path))


def _inside(root, name):
    dest = os.path.realpath(os.path.join(root, name))
    if not dest.startswith(os.path.realpath(root) + os.sep):
        raise cim.ArcgisError("El paquete trae rutas no válidas; no lo abrí.")
    return dest


def _seven_gdal(path, out):
    from osgeo import gdal
    if "/vsi7z/" not in (gdal.GetFileSystemsPrefixes() or []):
        return False
    root = "/vsi7z/{%s}" % path
    names = gdal.ReadDirRecursive(root) or []
    for name in names:
        dest = _inside(out, name)
        if name.endswith("/"):
            os.makedirs(dest, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        fh = gdal.VSIFOpenL("%s/%s" % (root, name), "rb")
        if fh is None:
            return False
        with open(dest, "wb") as target:
            while True:
                block = gdal.VSIFReadL(1, 1 << 20, fh)
                if not block:
                    break
                target.write(block)
        gdal.VSIFCloseL(fh)
    return cim.main_document(out) is not None


def _seven_exe(path, out):
    options = []
    for var in ("ProgramFiles", "ProgramFiles(x86)"):
        exe = os.path.join(os.environ.get(var) or "", "7-Zip", "7z.exe")
        if os.path.isfile(exe):
            options.append([exe, "x", "-y", "-o" + out, path])
    for name in ("7z", "7zz", "7za"):
        if shutil.which(name):
            options.append([shutil.which(name), "x", "-y", "-o" + out, path])
    tar = os.path.join(os.environ.get("SystemRoot") or "", "System32", "tar.exe")
    if os.path.isfile(tar):
        options.append([tar, "-xf", path, "-C", out])
    for command in options:
        try:
            subprocess.run(command, capture_output=True, timeout=900, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # nosec B603
        except (OSError, subprocess.SubprocessError):
            continue
        if cim.main_document(out):
            return True
    return False


def _document(path):
    """(documento, ruta del documento): abre el paquete si hace falta."""
    if cim.extension(path) in cim.PACKAGES:
        folder = _in_thread(lambda: unpack(path))
        path = cim.main_document(folder)
        if path is None:
            raise cim.ArcgisError("El paquete no trae un mapa ni capas de ArcGIS Pro (los de ArcMap traen .mxd, que es cerrado). Sus "
                                  "datos quedaron en %s." % os.path.normpath(folder))
    return _in_thread(lambda: cim.load(path)), path


# ------------------------------------------------------------------ descripción
def _amounts(layers, tables=0, rasters=0):
    """«3 capas, 1 tabla»: sólo lo que hay."""
    parts = [cad.amount(n, one, many) for n, one, many in ((layers, "capa", "capas"), (tables, "tabla", "tablas"), (rasters, "ráster", "rásters")) if n]
    return ", ".join(parts) or "0 capas"


def _rows(table):
    """«6 polígonos», «5 filas de tabla»."""
    g = table["geometry"] or ""
    for word, one, many in (("Polygon", "polígono", "polígonos"), ("Surface", "polígono", "polígonos"), ("Line", "línea", "líneas"),
                            ("Curve", "línea", "líneas"), ("Point", "punto", "puntos")):
        if word in g:
            return cad.amount(table["count"], one, many)
    return cad.amount(table["count"], "registro", "registros") if g else cad.amount(table["count"], "fila de tabla", "filas de tabla")


def describe(qtools, path):
    path = _find(path)
    name = os.path.basename(path.rstrip("/\\"))
    try:
        if cim.extension(path) in cim.DATABASES:
            data, using = _read_database(path)
            lines = ["«%s»: geodatabase con %s." % (name, _amounts(
                sum(1 for t in data["tables"] if t["geometry"]), sum(1 for t in data["tables"] if not t["geometry"]),
                len(data["rasters"])))]
            if using:
                lines.append("La leí con %s." % using)
            for t in data["tables"][:60]:
                lines.append("- %s%s: %s%s" % ((t["dataset"] + " / ") if t["dataset"] else "", t["name"], _rows(t),
                                            (", " + t["crs"]) if t["crs"] else ""))
            if len(data["tables"]) > 60:
                lines.append("- y %d más" % (len(data["tables"]) - 60))
            lines += ["- %s: ráster" % n for n, _u in data["rasters"][:20]]
            return {"message": "\n".join(lines), "path": path, "tables": [t["name"] for t in data["tables"]]}
        doc, real = _document(path)
    except cim.ArcgisError as exc:
        raise ToolError(str(exc))
    lines, cache = ["«%s»: %s de ArcGIS Pro%s." % (name, {"aprx": "proyecto", "mapx": "mapa", "lyrx": "capa", "pagx": "diseño"}[doc["kind"]],
                                                   (" " + doc["version"]) if doc["version"] else "")], {}
    for m in doc["maps"]:
        leaves = list(cim.flatten(m["layers"]))
        lines.append("En el mapa «%s» hay %s:" % (m["name"], cad.amount(len(leaves), "capa", "capas")) if doc["kind"] != "lyrx" else
                     "Capas: %d." % len(leaves))
        for n in leaves[:40]:
            src = cim.source_of(n["def"], doc["base"])
            state = {"featureservice": "servicio web", "tiles": "mapa base web", "mapservice": "servicio web"}.get(src["kind"], src["why"])
            if src["kind"] == "file":
                state = "sus datos están" if cim.locate(src["path"], doc["base"], cache) else "FALTAN sus datos (%s)" % src["path"]
            lines.append("- %s: %s" % (n["name"], state))
        if len(leaves) > 40:
            lines.append("- y %d más" % (len(leaves) - 40))
    if doc["layouts"]:
        lines.append("Diseños de impresión: %s (los diseños no se pasan a QGIS)." % ", ".join(doc["layouts"]))
    return {"message": "\n".join(lines), "path": real, "maps": [m["name"] for m in doc["maps"]]}


# ------------------------------------------------------------------ cargar
class _Loader:
    def __init__(self, qtools, base):
        self.qtools, self.base, self.cache = qtools, base, {}
        self.added, self.missing, self.skipped, self.notes, self.groups = [], [], [], [], []

    def layer(self, node):
        """Capa de QGIS con su estilo, o None (anota por qué)."""
        d, name = node["def"], node["name"]
        table = d.get("featureTable") or {}
        where = str(table.get("definitionExpression") or "").strip()
        src = cim.source_of(d, self.base)
        if src["kind"] == "unsupported":
            self.skipped.append("%s: %s" % (name, src["why"]))
            return None
        if src["kind"] == "file":
            place = cim.locate(src["path"], self.base, self.cache)
            if place is None:
                self.missing.append("%s (%s)" % (name, src["path"]))
                return None
            lyr = self._from_file(place, src, name, where)
        else:
            lyr = _service(src, name)
        if lyr is None or not lyr.isValid():
            self.missing.append("%s (%s)" % (name, src["url"] or src["path"]))
            return None
        if isinstance(lyr, QgsVectorLayer) and lyr.providerType() == "ogr":
            if where and "|layername=" not in lyr.source() and not lyr.setSubsetString(where):
                self.notes.append(_no_filter(name, where))
            fields = [f.name() for f in lyr.fields()]
            for fd in cim.items(table.get("fieldDescriptions")):
                f = cim.match_field(fd.get("fieldName"), fields)
                if f and fd.get("alias") and fd["alias"] != f:
                    lyr.setFieldAlias(lyr.fields().indexOf(f), str(fd["alias"]))
        if src["kind"] == "file":
            from .cim_style import apply_style
            try:
                lost = apply_style(lyr, d)
            except Exception as exc:  # noqa: BLE001 - un símbolo raro no debe impedir ver los datos
                lost = ["la simbología (%s)" % exc]
            if lost:
                self.notes.append("%s: no pasó igual %s" % (name, "; ".join(lost)))
        if src["joined"]:
            self.notes.append("%s: tenía una tabla unida que no se cargó" % name)
        return lyr

    def _filtered(self, place, table, name, where):
        lyr = _vector(place, table, name, where)
        if where and (not lyr.isValid() or lyr.featureCount() < 0):
            self.notes.append(_no_filter(name, where))
            lyr = _vector(place, table, name)
        return lyr

    def _from_file(self, place, src, name, where=""):
        dataset, low = str(src["dataset"]), place.lower()
        if low.endswith((".gdb", ".mdb")):
            if (src["factory"] or "").lower() == "raster":
                if place not in self.cache:
                    self.cache[place] = _in_thread(lambda: database(place))
                uri = next((u for n, u in self.cache[place]["rasters"] if n.lower() == dataset.lower()), None)
                return QgsRasterLayer(uri, name) if uri else None
            lyr = self._filtered(place, dataset, name, where)
            if place not in self.cache:
                self.cache[place] = _in_thread(lambda: database(place))
            _domains(lyr, next((t["codes"] for t in self.cache[place]["tables"] if t["name"].lower() == dataset.lower()), None))
            return lyr
        if low.endswith((".gpkg", ".sqlite", ".db")):
            return self._filtered(place, dataset.split(".")[-1], name, where)
        if low.endswith((".xlsx", ".xls")):
            return QgsVectorLayer("%s|layername=%s" % (place, dataset.strip("'").rstrip("$")), name, "ogr")
        inner = os.path.join(place, dataset.split(":")[0]) if os.path.isdir(place) else place
        if inner.lower().endswith((".dwg", ".dxf", ".dgn")):
            self.skipped.append("%s: es un plano CAD, dime «abre %s»" % (name, os.path.normpath(inner)))
            return None
        for p in (inner, inner + ".shp", inner + ".tif"):
            if os.path.isfile(p) or (os.path.isdir(p) and p == inner):
                v = QgsVectorLayer(p, name, "ogr") if p.lower().endswith((".shp", ".csv", ".txt", ".dbf", ".json", ".geojson")) else None
                return v if v is not None else QgsRasterLayer(p, name)
        return None

    def tree(self, nodes, parent, only):
        for node in nodes:
            if node["children"] is not None:
                kids = list(cim.flatten(node["children"]))
                if only is not None and not any(k is o for k in kids for o in only):
                    continue
                g = parent.addGroup(node["name"])
                self.tree(node["children"], g, only)
                if not g.children():
                    parent.removeChildNode(g)
                else:
                    g.setItemVisibilityChecked(node["visible"])
                    g.setExpanded(False)
                continue
            if only is not None and not any(node is o for o in only):
                continue
            before = len(self.missing) + len(self.skipped)
            lyr = self.layer(node)
            if lyr is None:
                if len(self.missing) + len(self.skipped) == before:
                    self.missing.append(node["name"])
                continue
            _project().addMapLayer(lyr, False)
            tree_node = parent.addLayer(lyr)
            tree_node.setItemVisibilityChecked(node["visible"] or only is not None)
            tree_node.setExpanded(False)
            self.added.append(lyr)
            self.qtools.mark_result(lyr)


def _no_filter(name, where):
    return "%s: el filtro «%s» no se pudo aplicar y se ven todos los registros" % (name, where[:80])


def _service(src, name):
    if src["kind"] == "featureservice":
        return QgsVectorLayer("crs='EPSG:3857' url='%s'" % src["url"], name, "arcgisfeatureserver")
    if src["kind"] == "tiles":
        url = "%s/tile/{z}/{y}/{x}" % src["url"]
        from urllib.parse import quote
        return QgsRasterLayer("type=xyz&zmin=0&zmax=19&url=%s" % quote(url, safe=":/{}"), name, "wms")
    return QgsRasterLayer("crs='EPSG:3857' format='PNG32' layer='' url='%s'" % src["url"], name, "arcgismapserver")


def _undo(qtools, title, loader_ids, groups):
    def undo():
        _project().removeMapLayers([i for i in loader_ids if _project().mapLayer(i) is not None])
        root = _project().layerTreeRoot()
        for name in groups:
            g = root.findGroup(name)
            if g is not None and not g.findLayers():
                g.parent().removeChildNode(g)
    qtools._push_undo("'%s'" % title, undo)


def open_any(qtools, path, layers=None, map=None, group=None, as_gpkg=False, crs=None):  # noqa: A002
    path = _find(path)
    try:
        if cim.extension(path) in cim.DATABASES:
            return _open_database(qtools, path, layers, group, as_gpkg, crs)
        return _open_document(qtools, path, layers, map)
    except cim.ArcgisError as exc:
        raise ToolError(str(exc))


def _open_database(qtools, path, layers, group, as_gpkg, crs):
    data, using = _read_database(path)
    title = group or os.path.basename(path.rstrip("/\\")).split(".")[0]
    nodes = [dict(t, kind="table") for t in data["tables"]] + [{"name": n, "uri": u, "kind": "raster", "dataset": None, "geometry": "raster"}
                                                               for n, u in data["rasters"]]
    absent = []
    if layers:
        nodes, absent = cim.pick(nodes, [str(w) for w in layers])
        if not nodes:
            raise ToolError("La geodatabase no tiene «%s». Tiene: %s." % (
                "», «".join(absent), ", ".join([t["name"] for t in data["tables"]] + [n for n, _u in data["rasters"]])[:900]))
    elif len(nodes) > MAX_TABLES:
        raise ToolError("La geodatabase tiene %d capas y tablas; dime cuáles abro. Las primeras: %s." % (
            len(nodes), ", ".join(n["name"] for n in nodes[:40])))
    source, copied = data["path"], None
    if as_gpkg:
        copied = source = _in_thread(lambda: _copy(data["path"], [n["name"] for n in nodes if n["kind"] == "table"], title))
    root = _project().layerTreeRoot()
    first = not _project().mapLayers()
    top = root.insertGroup(0, title)
    added, bad, by_name = [], list(absent), {}
    order = {"Point": 0, "Multi Point": 0, "Line String": 1, "Multi Line String": 1}
    for n in sorted(nodes, key=lambda n: (n["dataset"] or "", 4 if n["geometry"] is None else 3 if n["geometry"] == "raster" else
                                          order.get(n["geometry"], 2))):
        if n["kind"] == "raster":
            lyr = QgsRasterLayer(n["uri"], n["name"])
        elif copied:
            lyr = QgsVectorLayer("%s|layername=%s" % (source, n["name"]), n["name"], "ogr")
        else:
            lyr = _vector(source, n["name"], n["name"])
        if not lyr.isValid():
            bad.append(n["name"])
            continue
        if crs:
            c = QgsCoordinateReferenceSystem(str(crs))
            if c.isValid():
                lyr.setCrs(c)
        _domains(lyr, n.get("codes"))
        parent = top
        if n["dataset"]:
            parent = next((g for g in top.findGroups() if g.name() == n["dataset"]), None) or top.addGroup(n["dataset"])
        _project().addMapLayer(lyr, False)
        parent.addLayer(lyr)
        added.append(lyr)
        by_name[n["name"]] = lyr
        qtools.mark_result(lyr)
    if not added:
        root.removeChildNode(top)
        raise ToolError("QGIS no pudo abrir ninguna capa de «%s»." % os.path.basename(path))
    relations = _relations(data["relations"], by_name)
    _undo(qtools, title, [l.id() for l in added], [title])
    _finish(qtools, added, first, None)
    spatial = sum(1 for n in nodes if n["geometry"]) - len(bad) + len(absent)
    lines = ["Abrí de la geodatabase «%s»: %s." % (os.path.basename(path), _amounts(spatial, len(added) - spatial))]
    if using:
        lines.append("La leí con %s." % using)
    if copied:
        lines.append("Las copié a %s: ahí sí las puedes editar." % os.path.normpath(copied))
    else:
        lines.append("Están en modo de sólo lectura para no dañar la geodatabase. Para editarlas dime «pásala a GeoPackage».")
    if relations:
        lines.append("Relaciones entre tablas que conecté: %d." % relations)
    if data["hidden"]:
        lines.append("Tiene archivos adjuntos (fotos) que no cargué.")
    if bad:
        lines.append("No se abrieron: %s." % ", ".join(bad))
    return {"message": "\n".join(lines), "layers": [l.name() for l in added], "path": source, "group": title}


def _copy(path, names, title):
    from osgeo import gdal

    from .cad_tools import base_folder, free_path
    target = free_path(os.path.join(base_folder(), cim.FOLDER), title, ".gpkg")
    src = gdal.OpenEx(path, gdal.OF_VECTOR | gdal.OF_READONLY)
    out = gdal.VectorTranslate(target, src, options=["-f", "GPKG", "-nlt", "CONVERT_TO_LINEAR", "-preserve_fid", "-gt", "65536"] + list(names))
    if out is None:
        raise cim.ArcgisError("No pude copiar la geodatabase a GeoPackage: %s" % gdal.GetLastErrorMsg())
    del out
    return target


def _relations(found, by_name):
    from qgis.core import QgsRelation
    manager, count = _project().relationManager(), 0
    for name, left, lf, right, rf in found:
        a, b = by_name.get(left), by_name.get(right)
        if a is None or b is None or a.fields().indexOf(lf) < 0 or b.fields().indexOf(rf) < 0:
            continue
        r = QgsRelation()
        r.setId("owen_%s_%s" % (name, a.id()[-8:]))
        r.setName(name)
        r.setReferencedLayer(a.id())
        r.setReferencingLayer(b.id())
        r.addFieldPair(rf, lf)
        if r.isValid():
            manager.addRelation(r)
            count += 1
    return count


def _finish(qtools, added, first, crs):
    if first and crs is not None and crs.isValid():
        _project().setCrs(crs)
    elif first:
        for l in added:
            if l.isSpatial() and l.crs().isValid():
                _project().setCrs(l.crs())
                break
    ext = QgsRectangle()
    ref = next((l for l in added if l.isSpatial() and l.providerType() not in ("wms", "arcgismapserver", "arcgisfeatureserver") and
                not l.extent().isEmpty()), None)
    if ref is not None:
        for l in added:
            if l.crs() == ref.crs() and l.isSpatial() and l.providerType() == ref.providerType():
                ext.combineExtentWith(l.extent())
        qtools._canvas_extent_for(ref, ext)


def _open_document(qtools, path, layers, wanted_map):
    doc, real = _document(path)
    maps = doc["maps"]
    if wanted_map:
        maps, _none = cim.pick(maps, [str(wanted_map)])
        if not maps:
            raise ToolError("El proyecto no tiene un mapa «%s». Tiene: %s." % (wanted_map, ", ".join(m["name"] for m in doc["maps"])))
    elif len(maps) > 1 and layers:
        maps = [m for m in maps if cim.pick(list(cim.flatten(m["layers"])), [str(w) for w in layers])[0]] or maps
    if not maps:
        raise ToolError("«%s» no tiene mapas con capas." % os.path.basename(path))
    root, first = _project().layerTreeRoot(), not _project().mapLayers()
    loader, groups, absent = _Loader(qtools, doc["base"]), [], []
    crs = None
    for m in reversed(maps):
        only = None
        if layers:
            only, absent = cim.pick(list(cim.flatten(m["layers"])), [str(w) for w in layers])
        title = m["name"]
        top = root.insertGroup(0, title)
        loader.tree(m["layers"], top, only)
        for t in cim.flatten(m["tables"]):
            if only is None:
                loader.tree([t], top, None)
        if top.children():
            groups.append(title)
        else:
            root.removeChildNode(top)
        crs = QgsCoordinateReferenceSystem.fromEpsgId(int(m["wkid"])) if str(m["wkid"] or "").isdigit() else None
        if (crs is None or not crs.isValid()) and str(m["wkid"] or "").isdigit():
            crs = QgsCoordinateReferenceSystem("ESRI:%s" % m["wkid"])
        if (crs is None or not crs.isValid()) and m["wkt"]:
            crs = QgsCoordinateReferenceSystem.fromWkt(m["wkt"])
    missing = "\n".join("- " + x for x in loader.missing[:15])
    if not loader.added:
        detail = "\n".join("- " + x for x in loader.skipped[:15])
        if loader.missing:
            raise ToolError("«%s» sólo guarda el estilo y la ruta de los datos, no los datos, y no los encuentro:\n%s\nCopia esos datos en "
                            "la misma carpeta. Si ya tienes la capa en el proyecto, dime «aplica el estilo %s a <capa>»." % (
                                os.path.basename(path), missing, os.path.basename(real)))
        raise ToolError("No pude abrir capas de «%s»:\n%s" % (os.path.basename(path), detail or "- no trae lo que pediste"))
    _undo(qtools, os.path.basename(path), [l.id() for l in loader.added], groups)
    _finish(qtools, loader.added, first, crs)
    lines = ["Abrí «%s» con su simbología de ArcGIS: %s." % (os.path.basename(path), cad.amount(len(loader.added), "capa", "capas") + (
        (", %d mapas" % len(groups)) if len(groups) > 1 else ""))]
    if loader.missing:
        lines.append("No encontré los datos de:\n%s\nCópialos en la carpeta del archivo y vuelve a pedírmelo." % missing)
    if loader.skipped:
        lines.append("No se pueden abrir en QGIS:\n%s" % "\n".join("- " + x for x in loader.skipped[:15]))
    if loader.notes:
        lines.append("Revisa esto:\n%s" % "\n".join("- " + x for x in loader.notes[:15]))
    if absent:
        lines.append("No está en el archivo: %s." % ", ".join(absent))
    if doc["layouts"]:
        lines.append("Los diseños de impresión (%s) no se pasan a QGIS; pídeme un mapa y lo armo aquí." % ", ".join(doc["layouts"][:6]))
    return {"message": "\n".join(lines), "layers": [l.name() for l in loader.added], "path": real, "missing": loader.missing}


# ------------------------------------------------------------------ registro
def register(qtools):
    reg = qtools.registry

    @reg.tool("open_arcgis",
              "Abre archivos de ArcGIS: geodatabase (.gdb, .mdb), capa (.lyrx), mapa (.mapx), proyecto (.aprx) o paquete (.mpkx, "
              ".lpkx, .ppkx), con sus grupos y simbología. Dice qué datos faltan y qué no se puede leer.",
              [Param("path", "string", "ruta o nombre del archivo o de la carpeta .gdb"),
               Param("layers", "array", "sólo estas capas o tablas", required=False),
               Param("map", "string", "sólo este mapa del proyecto", required=False),
               Param("as_gpkg", "boolean", "copiar la geodatabase a GeoPackage para poder editarla", required=False, default=False)],
              risk=RISK_EDIT, aliases={"file": "path", "archivo": "path", "ruta": "path", "capas": "layers", "layer": "layers",
                                       "mapa": "map", "gpkg": "as_gpkg"})
    def open_arcgis(path, layers=None, map=None, as_gpkg=False):  # noqa: A002
        return open_any(qtools, path, layers, map, as_gpkg=bool(as_gpkg))

    @reg.tool("apply_arcgis_style",
              "Pone en una capa del proyecto la simbología y las etiquetas de un archivo .lyrx (o .mapx, .aprx, .lpkx) de ArcGIS Pro.",
              [Param("layer", "string", "capa del proyecto"), Param("path", "string", "ruta o nombre del archivo .lyrx"),
               Param("source_layer", "string", "cuál capa del archivo, si trae varias", required=False)],
              risk=RISK_EDIT, aliases={"capa": "layer", "file": "path", "archivo": "path", "style": "path", "estilo": "path"})
    def apply_arcgis_style(layer, path, source_layer=None):
        lyr = qtools.resolve_layer(layer)
        found = _find(path)
        if cim.extension(found) in cim.DATABASES:
            raise ToolError("Una geodatabase no guarda estilos: dame el .lyrx.")
        try:
            doc, _real = _document(found)
        except cim.ArcgisError as exc:
            raise ToolError(str(exc))
        from .cim_style import apply_style, geometry_of
        nodes = [n for m in doc["maps"] for n in cim.flatten(m["layers"]) if n["def"].get("renderer") or n["def"].get("colorizer")]
        if source_layer:
            nodes = cim.pick(nodes, [source_layer])[0]
        from qgis.core import QgsWkbTypes
        want = "raster" if isinstance(lyr, QgsRasterLayer) else {
            QgsWkbTypes.PointGeometry: "point", QgsWkbTypes.LineGeometry: "line", QgsWkbTypes.PolygonGeometry: "polygon"}.get(
                lyr.geometryType() if isinstance(lyr, QgsVectorLayer) else None)
        fit = [n for n in nodes if geometry_of(n["def"]) in (want, None)]
        if not fit:
            names = {"point": "puntos", "line": "líneas", "polygon": "polígonos", "raster": "un ráster"}
            raise ToolError("«%s» no trae simbología para %s, que es lo que tiene '%s'." % (
                os.path.basename(found), names.get(want, "esta capa"), lyr.name()))
        named = cim.pick(fit, [lyr.name()])[0]
        node = (named or fit)[0]
        if len(fit) > 1 and not named and not source_layer:
            raise ToolError("El archivo trae varias capas: %s. ¿Cuál estilo uso para '%s'?" % (", ".join(n["name"] for n in fit[:20]), lyr.name()))
        from qgis.PyQt.QtXml import QDomDocument
        before = QDomDocument("qgis")
        lyr.exportNamedStyle(before)
        lost = apply_style(lyr, node["def"])
        lid = lyr.id()

        def undo():
            target = _project().mapLayer(lid)
            if target is not None:
                target.importNamedStyle(before)
                target.triggerRepaint()
                target.emitStyleChanged()
        qtools._push_undo("estilo de '%s'" % lyr.name(), undo)
        lyr.emitStyleChanged()
        msg = "Puse en '%s' la simbología de «%s»." % (lyr.name(), node["name"])
        if lost:
            msg += " No pasó igual: %s." % "; ".join(lost)
        return {"message": msg, "layer": lyr.name()}
