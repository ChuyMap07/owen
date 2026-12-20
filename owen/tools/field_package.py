"""Carpetas portátiles de captura, importación sin sobrescribir y fichas en PDF."""
import json
from pathlib import Path
import re
from tempfile import mkdtemp
from uuid import uuid4

from qgis.core import (QgsDefaultValue, QgsEditorWidgetSetup, QgsFieldConstraints,
                       QgsProject, QgsVectorLayer)
from .registry import Param, RISK_EDIT, ToolError
from . import rkit

TEMPLATES = {
    "afloramientos": ["Ígnea", "Sedimentaria", "Metamórfica", "Sin identificar"],
    "uso_suelo": ["Bosque", "Cultivo", "Urbano", "Pastizal", "Agua", "Otro"],
    "riesgos": ["Inundación", "Deslizamiento", "Daño estructural", "Otro"],
    "suelos": ["Arenoso", "Arcilloso", "Limoso", "Mixto"],
    "arboles": ["Sano", "Enfermo", "Seco", "Tocón"],
    "gps": ["Control", "Verificación", "Referencia"],
}


def _folder():
    from .source_tools import ask_download_dir
    root = ask_download_dir()
    if not root:
        raise ToolError("Selecciona primero la carpeta de descargas.")
    return Path(root)


def _inside(root, path):
    candidate = (root / path).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        raise ToolError("La ruta debe estar dentro del paquete.")
    return candidate


def _package(folder):
    root = Path(folder).resolve()
    try:
        manifest = json.loads(_inside(root, "campo.json").read_text(encoding="utf-8"))
        if not re.fullmatch("[a-f0-9]{32}", manifest["id"]) or manifest["template"] not in TEMPLATES:
            raise ValueError()
        return root, manifest
    except (OSError, TypeError, KeyError, ValueError):
        raise ToolError("Elige la carpeta que contiene el archivo campo.json de Owen.")


def _prepare(template, fields, area, qtools, sources, local):
    from osgeo import ogr, osr
    from qgis.core import Qgis, QgsCoordinateReferenceSystem
    extra = [str(s).strip().lower() for s in fields]
    if len(extra) > 20 or len(set(extra)) != len(extra) or any(
            not re.fullmatch("[a-z][a-z0-9_]{0,30}", k) or k in
            ("fid", "geom", "uuid", "fecha", "tipo", "foto", "notas") for k in extra):
        raise ToolError("Elige hasta veinte campos de texto distintos, sin espacios ni acentos.")
    if (sources or local) and area is None:
        raise ToolError("Selecciona el área que cubrirá el mapa base.")
    folder = Path(mkdtemp(prefix="Campo_"+template+"_", dir=str(_folder())))
    (folder/"DCIM").mkdir()
    target = folder/"captura.gpkg"
    sr = osr.SpatialReference()
    sr.ImportFromEPSG(4326)
    db = ogr.GetDriverByName("GPKG").CreateDataSource(str(target))
    table = db.CreateLayer("captura", sr, ogr.wkbPoint)
    for name in ["uuid", "fecha", "tipo", "foto", "notas"] + extra:
        field = ogr.FieldDefn(name, ogr.OFTDateTime if name == "fecha" else ogr.OFTString)
        if name in ("uuid", "tipo", "fecha"):
            field.SetNullable(False)
        if name == "uuid":
            field.SetUnique(True)
        if table.CreateField(field) != 0:
            raise ToolError("No pude crear el campo %s." % name)
    table = db = None
    project = QgsProject()
    project.setFileName(str(folder/"campo.qgz"))
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
    if hasattr(project, "setFilePathStorage"):
        project.setFilePathStorage(Qgis.FilePathType.Relative)
    manifest = dict(id=uuid4().hex, template=template)
    if sources or local:
        from .field_maps import prepare_map
        manifest["bounds"] = prepare_map(qtools, area, sources, local, folder, project)
    if area is not None:
        from qgis.core import QgsVectorFileWriter as Writer, QgsFillSymbol
        if not isinstance(area, QgsVectorLayer):
            raise ToolError("Selecciona una capa vectorial para llevar como referencia local.")
        options = Writer.SaveVectorOptions()
        options.driverName = "GPKG"
        options.onlySelectedFeatures = area.selectedFeatureCount() > 0
        path = str(folder/"referencia.gpkg")
        error = Writer.writeAsVectorFormatV3(area, path, QgsProject.instance().transformContext(), options)
        if int(getattr(error[0], "value", error[0])) != 0:
            raise ToolError("No se pudo crear la referencia local.")
        ref = QgsVectorLayer(path, "Referencia", "ogr")
        if not ref.isValid():
            raise ToolError("No pude abrir la referencia local.")
        if "bounds" in manifest and int(getattr(ref.geometryType(), "value", ref.geometryType())) == 2:
            ref.renderer().setSymbol(QgsFillSymbol.createSimple({"style": "no", "outline_color": "#cc4c02"}))
        ref.setReadOnly(True)
        ref.setCustomProperty("QFieldSync/action", "copy")
        project.addMapLayer(ref)
    layer = QgsVectorLayer(str(target), template, "ogr")
    if not layer.isValid():
        raise ToolError("No se pudo abrir la capa de captura.")
    index = layer.fields().indexOf
    layer.setDefaultValueDefinition(index("uuid"), QgsDefaultValue("uuid()"))
    layer.setDefaultValueDefinition(index("fecha"), QgsDefaultValue("now()"))
    layer.setEditorWidgetSetup(index("tipo"), QgsEditorWidgetSetup(
        "ValueMap", {"map": [{k: k} for k in TEMPLATES[template]]}))
    layer.setEditorWidgetSetup(index("foto"), QgsEditorWidgetSetup(
        "ExternalResource", {"RelativeStorage": 1, "DocumentViewer": 1, "StorageMode": 0}))
    constraints = getattr(QgsFieldConstraints, "Constraint", QgsFieldConstraints)
    for key in ("uuid", "fecha", "tipo"):
        layer.setFieldConstraint(index(key), constraints.ConstraintNotNull)
    layer.setFieldConstraint(index("uuid"), constraints.ConstraintUnique)
    layer.setCustomProperty("QFieldSync/action", "copy")
    project.addMapLayer(layer)
    if not project.write():
        raise ToolError("QGIS no pudo guardar el proyecto de campo.")
    project.clear()
    (folder/"campo.json").write_text(json.dumps(manifest), encoding="utf-8")
    from .field_sync import package
    packed, note = package(folder, manifest["id"])
    return {"message": "Preparé %s. Copia la carpeta completa al dispositivo. Abre campo.qgz y conserva "
                       "las fotos en DCIM. %s" % (packed or folder, "Verifica el mapa base y su cobertura antes de salir."
                                                      if "bounds" in manifest else "No se añadió mapa base.") + " " + note,
            "folder": str(packed or folder), "original": str(folder), "qfieldsync": bool(packed)}


def _read(root):
    from osgeo import ogr
    dataset = ogr.Open(str(_inside(root, "captura.gpkg")), 0)
    if dataset is None or dataset.GetLayerByName("captura") is None:
        raise ToolError("El GeoPackage de captura no está disponible.")
    rows = []
    for feature in dataset.GetLayerByName("captura"):
        if feature.GetGeometryRef() is None or feature.GetGeometryRef().GetGeometryName() != "POINT":
            raise ToolError("Hay una captura sin punto válido.")
        row = json.loads(feature.ExportToJson())
        props = row["properties"]
        if props.get("foto"):
            photo = _inside(root, props["foto"])
            if photo.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
                raise ToolError("Se admiten fotos JPEG, PNG o WebP dentro del paquete.")
        rows.append(row)
    if not rows:
        raise ToolError("Todavía no hay puntos de captura.")
    ids = {r["properties"].get("uuid") for r in rows}
    if None in ids or "" in ids or len(ids) != len(rows):
        raise ToolError("Revisa los identificadores vacíos o repetidos.")
    return rows


def _import(qtools, root, info, rows):
    import shutil
    base = _folder()/"Campo_recibido"
    base.mkdir(exist_ok=True)
    folder = base / info["id"]
    if folder.exists():
        raise ToolError("Ya recibí ese paquete en esta carpeta. No duplico los registros.")
    staging = Path(mkdtemp(dir=str(base), prefix="recibiendo_"))
    (staging/"DCIM").mkdir()
    photos = 0
    for i, row in enumerate(rows):
        props = row["properties"]
        if props.get("foto"):
            photo = _inside(root, props["foto"])
            if photo.is_file():
                rel = "DCIM/%05d%s" % (i+1, photo.suffix.lower())
                shutil.copyfile(str(photo), str(staging/rel))
                props["foto"] = rel
                photos += 1
            else:
                props["foto"] = None
    out = staging/"captura.geojson"
    out.write_text(json.dumps({"type": "FeatureCollection", "features": rows}, ensure_ascii=False), encoding="utf-8")
    staging.rename(folder)
    layer = QgsVectorLayer(str(folder/out.name), "Campo "+info["template"], "ogr")
    if not layer.isValid():
        raise ToolError("No se pudo abrir la copia de los registros.")
    QgsProject.instance().addMapLayer(layer)
    qtools.mark_result(layer)
    qtools._push_undo(layer.name(), lambda lid=layer.id(): QgsProject.instance().removeMapLayer(lid))
    return {"message": "Recibí %d puntos y %d fotos en %s. El original se conserva." % (len(rows), photos, folder),
            "count": len(rows), "photos": photos, "folder": str(folder), "layers": [layer.name()]}


def _pdf(root, info, rows):
    from qgis.PyQt.QtGui import QColor, QFont, QImage, QPainter, QPdfWriter
    from qgis.PyQt.QtCore import QRect
    if len(rows) > 500:
        raise ToolError("Divide la campaña en paquetes de hasta 500 puntos para las fichas.")
    path = rkit.out_path("fichas_"+info["template"], ".pdf")
    writer = QPdfWriter(path)
    writer.setResolution(100)
    from .field_maps import preview
    base = preview(root, info, _inside)
    painter = QPainter(writer)
    if not painter.isActive():
        raise ToolError("No pude abrir el PDF de salida.")
    coords = [r["geometry"]["coordinates"] for r in rows]
    xs, ys = zip(*[xy[:2] for xy in coords])
    left, top = min(xs), max(ys)
    scale = min(610/max(.0001, max(xs)-left), 245/max(.0001, top-min(ys)))
    try:
        for i, row in enumerate(rows):
            if i:
                writer.newPage()
            p = row["properties"]
            painter.setPen(QColor("#173f54"))
            painter.setFont(QFont("Arial", 18))
            painter.drawText(45, 70, "Campo · %s · %d/%d" % (info["template"], i+1, len(rows)))
            painter.setFont(QFont("Arial", 11))
            painter.drawText(45, 110, "Tipo %s     Fecha %s" % (str(p.get("tipo"))[:32], p.get("fecha")))
            painter.drawText(45, 140, "WGS 84 · Longitud %.6f     Latitud %.6f" % (xs[i], ys[i]))
            painter.drawText(45, 170, str(p.get("notas") or "")[:80])
            painter.drawText(45, 230, "Ubicación en la campaña · Norte arriba")
            painter.fillRect(45, 250, 670, 300, QColor("#e9f1f2"))
            on_map = False
            if base:
                image, (xmin, ymin, xmax, ymax) = base
                on_map = xmin <= xs[i] <= xmax and ymin <= ys[i] <= ymax
                if on_map:
                    painter.drawImage(QRect(45, 250, 670, 300), image)
                else:
                    painter.drawText(410, 230, "Fuera del mapa base")
            for j in list(range(len(rows)))+[i]:
                if on_map:
                    if not xmin <= xs[j] <= xmax or not ymin <= ys[j] <= ymax:
                        continue
                    x = 45 + (xs[j]-xmin)*670/(xmax-xmin)
                    y = 250 + (ymax-ys[j])*300/(ymax-ymin)
                else:
                    x, y = 380+(xs[j]-(left+max(xs))/2)*scale, 400-(ys[j]-(top+min(ys))/2)*scale
                painter.setBrush(QColor("#d74128" if j == i else "#79a7ad"))
                radius = 8 if j == i else 4
                painter.drawEllipse(int(x)-radius, int(y)-radius, 2*radius, 2*radius)
            if p.get("foto"):
                image = QImage(str(_inside(root, p["foto"])))
                if not image.isNull():
                    ratio = min(670/image.width(), 440/image.height())
                    painter.drawImage(QRect(45, 580, int(image.width()*ratio), int(image.height()*ratio)), image)
                else:
                    painter.drawText(45, 600, "Foto no disponible")
    finally:
        painter.end()
    return {"message": "Generé %d fichas en %s." % (len(rows), path), "path": path, "count": len(rows)}


def register(qtools):
    reg = qtools.registry

    @reg.tool("prepare_field_project", "Prepara proyecto portátil para QField con una capa por archivo.",
              [Param("template", "string", "tema", enum=list(TEMPLATES)),
               Param("area", "string", "capa de referencia local", required=False),
               Param("fields", "array", "campos de texto adicionales", required=False),
               Param("basemap", "array", "capas locales para el mapa base", required=False),
               Param("support", "array", "descargas opcionales en México (inegi, cem, sgm, usv), pueden ocupar varios GB",
                     required=False)], risk=RISK_EDIT)
    def prepare_field_project(template, area=None, fields=None, basemap=None, support=None):
        return _prepare(template, fields or [], qtools.resolve_layer(area) if area else None,
                        qtools, support or [], basemap or [])

    params = [Param("folder", "string", "carpeta del paquete de captura de Owen")]

    @reg.tool("import_field_data", "Recibe una vez por carpeta de destino las capturas y sus fotografías.",
              params, risk=RISK_EDIT)
    def import_field_data(folder):
        root, info = _package(folder)
        return _import(qtools, root, info, _read(root))

    @reg.tool("field_report", "Fichas en PDF por punto, con coordenadas, ubicación y foto.", params, risk=RISK_EDIT)
    def field_report(folder):
        root, info = _package(folder)
        return _pdf(root, info, _read(root))
