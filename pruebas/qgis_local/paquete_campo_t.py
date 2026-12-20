"""Proyectos portátiles, simulación de captura, paquete duplicado y fichas con fotografía."""
from pathlib import Path
import sys
import os
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from osgeo import ogr, gdal
from qgis.core import QgsApplication, QgsProject, Qgis, QgsVectorLayer, QgsFeature, QgsGeometry
from qgis.PyQt.QtGui import QImage
from owen.tools import field_package as field
from owen.tools.registry import ToolRegistry, ToolError


def test(folder):
    gdal.UseExceptions()
    project = QgsProject.instance()
    project.writeEntry("owen", "output_folder", folder)
    reg = ToolRegistry()
    area = QgsVectorLayer("Polygon?crs=EPSG:4326", "cuenca", "memory")
    geom = QgsFeature()
    geom.setGeometry(QgsGeometry.fromWkt("POLYGON((-99.3 19.2,-99.1 19.2,-99.1 19.4,-99.3 19.4,-99.3 19.2))"))
    area.dataProvider().addFeatures([geom])
    area.updateExtents()
    project.addMapLayer(area)
    qtools = SimpleNamespace(registry=reg, mark_result=lambda _: None, _push_undo=lambda *_: None,
                             resolve_layer=lambda _: area)
    field.register(qtools)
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
        from owen.tools import field_maps
        calls = []

        def simulated(tool, args):
            calls.append(tool)
            if tool == "download_inegi_charts":
                return {"charts": [{"code": "F14B24"}]}
            return {"layers": [area.id()]}

        with patch.object(reg, "execute", side_effect=simulated):
            for src in field_maps.DOWNLOADS:
                assert field_maps._download(qtools, area, src) == [area]
        assert calls == ["download_inegi_charts", "load_inegi_layers", "download_cem",
                         "download_sgm_charts", "download_land_use"]
        native = os.environ.get("OWEN_TEST_QFIELDSYNC")
        if native:
            plugins = Path(native).resolve()
            sys.path.insert(0, str(plugins))
            import qfieldsync
            assert Path(qfieldsync.__file__).resolve().parent == plugins/"qfieldsync"
        result = reg.execute("prepare_field_project", dict(template="gps", area=area.id(), basemap=[area.id()]))
        if native:
            assert result["qfieldsync"] and result["folder"] != result["original"], result
            assert Path(result["original"],"campo.qgz").is_file()
            assert project.mapLayer(area.id()) == area
            assert Path(result["folder"], "fuentes.txt").is_file()
            assert field._package(Path(result["original"]))[1]["id"] == field._package(Path(result["folder"]))[1]["id"]
            print("OK QFieldSync nativo, proyecto abierto intacto")
        else:
            assert result["folder"] == result["original"] and not result["qfieldsync"]
        root = Path(result["folder"])
        assert q.read(str(root/"campo.qgz"))
        assert len(q.mapLayers()) == 3 and all(l.isValid() for l in q.mapLayers().values())
        assert q.mapLayersByName("Mapa de apoyo")[0].crs().authid() == "EPSG:4326"
        q.clear()
        ds = gdal.Open(str(root/"base.tif"))
        assert ds.RasterXSize == 2010 and ds.GetGeoTransform()[5] < 0
        assert ds.GetRasterBand(4).GetStatistics(0, 1)[1] > 0
        ds = None
        assert field_maps.preview(root, field._package(root)[1], field._inside)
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
        print("OK", Qgis.QGIS_VERSION, "seis proyectos, mapa local, apoyos, captura, foto, duplicado, rutas, PDF")


with TemporaryDirectory() as folder:
    app = QgsApplication([], False, folder)
    app.initQgis()
    try:
        test(folder)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
