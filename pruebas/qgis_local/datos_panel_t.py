"""Ejercicio del panel de datos con capas del directorio de pruebas y la base efímera de CI."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from osgeo import ogr
from qgis.core import QgsApplication, QgsProject, QgsProviderRegistry, Qgis
from qgis.PyQt.QtWidgets import QFileDialog, QMessageBox

from owen.ui.data_hub import DataHub, connect_button, mark
from owen.ui import theme, data_icons
from owen.core import i18n
from owen.tools import layer_tools, coords_tools, work_tools, data_tools
from owen.tools.registry import ToolRegistry, ToolError


def book(path):
    data = ogr.GetDriverByName("XLSX").CreateDataSource(str(path))
    for name in ("Resumen", "Localidades"):
        sheet = data.CreateLayer(name, geom_type=ogr.wkbNone)
        for field in ("Clave", "Longitud", "Latitud"):
            sheet.CreateField(ogr.FieldDefn(field, ogr.OFTString))
        for code, x, y in (("001", "-98.27", "26.08"), ("002", "-98.31", "26.03")):
            row = ogr.Feature(sheet.GetLayerDefn())
            row.SetField(0, code)
            row.SetField(1, x)
            row.SetField(2, y)
            assert sheet.CreateFeature(row) == 0
        row = sheet = None
    data = None


def test(root):
    i18n._STATE["lang"] = "es"
    project = QgsProject.instance()
    reg = ToolRegistry()
    q = SimpleNamespace(registry=reg, mark_result=lambda _: None, _push_undo=lambda *_: None,
                        resolve_layer=lambda ref, **kw: project.mapLayer(ref))
    for module in (layer_tools, coords_tools, work_tools, data_tools):
        module.register(q)
    q._field = lambda lyr, name: name
    hub = DataHub(q)
    hub.open_page("excel")
    from qgis.PyQt.QtCore import Qt
    hub.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    hub.show()
    path = root/"campo.xlsx"
    book(path)
    hub.set_file("excel", str(path))
    form = hub.files["excel"]
    assert form["sheet"].count() == 2
    form["sheet"].setCurrentIndex(1)
    assert form["preview"].rowCount() == 2 and hub.x.currentText() == "Longitud"
    assert hub.y.currentText() == "Latitud"
    hub.points()
    layer = next(iter(project.mapLayers().values()))
    assert layer.featureCount() == 2 and next(layer.getFeatures()).geometry().asPoint().x() == -98.27
    strip = connect_button(hub.open_page, theme.tokens())
    opened = [a for a in strip.menu().actions() if not a.isSeparator()]
    assert len(opened) == hub.nav.count()
    opened[2].trigger()
    assert hub.stack.currentIndex() == 2
    # conexiones del teléfono y del proyecto: cada una con su icono y su función
    calls = []
    more = connect_button(hub.open_page, theme.tokens(), (("Teléfono", (
        ("qfield", "Conectar QField", lambda: calls.append("qfield")),
        ("telegram", "Conectar Telegram", lambda: calls.append("telegram")))),))
    assert list(more.links) == ["qfield", "telegram"]
    assert all(not a.icon().isNull() for a in more.links.values())
    more.links["telegram"].trigger()
    assert calls == ["telegram"]
    plain_tip = more.toolTip()
    mark(more, "telegram", "Telegram · 2 pendientes")
    assert more.toolTip().endswith("Telegram · 2 pendientes")
    mark(more, "telegram", "")
    assert more.toolTip() == plain_tip
    strip.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    strip.show()
    QgsApplication.processEvents()
    if os.environ.get("OWEN_PANEL_SNAPSHOT"):
        folder = Path(os.environ["OWEN_PANEL_SNAPSHOT"])
        hub.grab().save(str(folder/"hojas.png"))
        strip.grab().save(str(folder/"barra.png"))
    hub.load_file("excel")
    plain = next(l for l in project.mapLayers().values() if l.id() != layer.id())
    assert plain.featureCount() == 2 and next(plain.getFeatures())["Clave"] == "001"
    hub.open_page("join")
    hub.left.setCurrentIndex(hub.left.findData(layer.id()))
    hub.right.setCurrentIndex(hub.right.findData(plain.id()))
    assert hub.left.currentText() != hub.right.currentText()
    assert not hub.apply_join.isEnabled()
    hub.review()
    assert hub.apply_join.isEnabled(), hub.review_text.text()
    assert not layer.vectorJoins() and "001" not in hub.review_text.text()
    if os.environ.get("OWEN_PANEL_SNAPSHOT"):
        QgsApplication.processEvents()
        hub.grab().save(str(folder/"union.png"))
    hub.lkey.setCurrentIndex(-1)
    assert not hub.apply_join.isEnabled()
    hub.lkey.setCurrentText("Clave")
    hub.review()
    hub.review(True)
    assert layer.vectorJoins() and "tabla_Longitud" in layer.fields().names()
    layer.removeJoin(plain.id())
    hub.advice()
    assert "GeoPackage" in hub.review_text.text()
    project.removeMapLayer(plain.id())
    hub.open_page("save")
    destination = root/"puntos.gpkg"
    with patch.object(QFileDialog, "getSaveFileName", return_value=(str(destination), "")):
        hub.save_copy()
        try:
            hub.save_copy()
            raise AssertionError("Se sobrescribió el archivo.")
        except ToolError:
            pass
    hub.open_page("gpkg")
    hub.set_file("gpkg", str(destination))
    hub.load_file("gpkg")
    assert len(project.mapLayers()) == 2
    tab = root/"ejemplo.csv"
    tab.write_text("sitio,x,y,token\nuno,-99,21,ocultar\ndos,-98,22,ocultar\n", encoding="utf-8")
    hub.open_page("excel")
    hub.set_file("excel", str(tab))
    assert form["preview"].item(0, 3).text() == "••••"
    hub.load_file("excel")
    assert len(project.mapLayers()) == 3
    with patch.object(data_icons, "launch", return_value=False):
        hub.launch("pgadmin")
        assert hub.status.text()
    hub.open_page("postgres")
    if os.environ.get("OWEN_PANEL_SNAPSHOT"):
        hub.grab().save(str(folder/"postgres.png"))
    if os.environ.get("OWEN_POSTGIS_TEST"):
        from processing.core.Processing import Processing
        Processing.initialize()
        md = QgsProviderRegistry.instance().providerMetadata("postgres")
        conn = md.createConnection(os.environ["OWEN_POSTGIS_TEST"], {"saveUsername": True, "savePassword": True})
        md.saveConnection(conn, "owen_panel")
        hub.open_page("postgres")
        hub.db.setCurrentIndex(hub.db.findData("owen_panel"))
        hub.connect_db()
        assert hub.schema.currentText() == "public"
        hub.pg_layer.setCurrentIndex(hub.pg_layer.findData(layer.id()))
        hub.dest.setText("panel_test")
        buttons = getattr(QMessageBox, "StandardButton", QMessageBox)
        with patch.object(QMessageBox, "exec" if hasattr(QMessageBox, "exec") else "exec_", return_value=buttons.No):
            hub.upload()
        assert hub.table.findText("panel_test") < 0
        with patch.object(QMessageBox, "exec" if hasattr(QMessageBox, "exec") else "exec_", return_value=buttons.Yes):
            hub.upload()
        assert hub.table.findText("panel_test") >= 0
        hub.add_table()
        assert project.mapLayersByName("panel_test")[0].featureCount() == 2
        hub.upload()
        assert "ya existe" in hub.status.text()
    hub.close()
    strip.close()
    assert all(not f["layer"] for f in hub.files.values())
    hub.deleteLater()
    strip.deleteLater()
    QgsApplication.processEvents()
    print("OK", Qgis.QGIS_VERSION, "dos hojas, puntos, GeoPackage, CSV y conexiones")


with TemporaryDirectory() as folder:
    app = QgsApplication([], True, folder)
    app.initQgis()
    try:
        test(Path(folder))
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
