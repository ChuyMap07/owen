"""Proyectos portátiles, simulación de captura, paquete duplicado y fichas con fotografía."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from osgeo import ogr, gdal
from qgis.core import QgsApplication, QgsProject, Qgis
from qgis.PyQt.QtGui import QImage
from owen.tools import field_package as field
from owen.tools.registry import ToolRegistry, ToolError


def test(folder):
    gdal.UseExceptions()
    project = QgsProject.instance()
    project.writeEntry("owen", "output_folder", folder)
    reg = ToolRegistry()
    field.register(SimpleNamespace(registry=reg, mark_result=lambda _: None, _push_undo=lambda *_: None))
    with patch.object(field, "_folder", return_value=Path(folder)):
        for k in field.TEMPLATES:
            result = reg.execute("prepare_field_project", dict(template=k, fields=["autor"]))
            root = Path(result["folder"])
            q = QgsProject()
            assert q.read(str(root/"campo.qgz"))
            layer = next(iter(q.mapLayers().values()))
            assert layer.isValid() and layer.customProperty("QFieldSync/action") == "copy"
            assert layer.editorWidgetSetup(layer.fields().indexOf("tipo")).type() == "ValueMap"
            assert layer.defaultValueDefinition(layer.fields().indexOf("uuid")).expression() == "uuid()"
            q.clear()
        formats = getattr(QImage, "Format", QImage)
        img = QImage(20, 20, formats.Format_RGB32)
        img.fill(0)
        assert img.save(str(root/"DCIM"/"p.png"))
        ds = ogr.Open(str(root/"captura.gpkg"), 1)
        table = ds.GetLayer(0)
        feat = ogr.Feature(table.GetLayerDefn())
        feat.SetGeometry(ogr.CreateGeometryFromWkt("POINT(-99.2 19.3)"))
        for key, val in dict(uuid="identificador", fecha="2026/01/01 12:00:00", tipo="Control", foto="DCIM/p.png").items():
            feat.SetField(key, val)
        assert table.CreateFeature(feat) == 0
        feat = table = ds = None
        args = {"folder": str(root)}
        got = reg.execute("import_field_data", args)
        assert got["photos"] == got["count"] == 1
        for fn in (lambda: reg.execute("import_field_data", args), lambda: field._inside(root, "../otro.jpg")):
            try:
                fn()
            except ToolError:
                continue
            raise AssertionError("Faltó rechazar el duplicado o la ruta")
        pdf = reg.execute("field_report", args)
        assert Path(pdf["path"]).read_bytes().startswith(b"%PDF")
        print("OK", Qgis.QGIS_VERSION, "seis proyectos, captura, foto, duplicado, rutas, PDF")


with TemporaryDirectory() as folder:
    app = QgsApplication([], False, folder)
    app.initQgis()
    try:
        test(folder)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
