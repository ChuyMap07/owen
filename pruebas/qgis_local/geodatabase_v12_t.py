"""Una geodatabase local con dos versiones y una tabla auxiliar."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from osgeo import ogr, osr
from qgis.core import QgsApplication, QgsProject, QgsVectorLayer
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QFileDialog
from owen.core import i18n
from owen.tools.qgis_tools import QgisTools
from owen.ui.data_hub import DataHub


def fixture(path, driver):
    ds = driver.CreateDataSource(str(path))
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(32614)
    for i, name in enumerate(("Campo_Enero", "Campo_Junio", "Lista")):
        layer = ds.CreateLayer(name, crs if i != 2 else None, ogr.wkbPoint if i != 2 else ogr.wkbNone)
        for field in ("folio", "estado", "token"):
            assert layer.CreateField(ogr.FieldDefn(field, ogr.OFTString)) == 0
        for j in range(3):
            row = ogr.Feature(layer.GetLayerDefn())
            row.SetField("folio", str(j).zfill(3))
            row.SetField("estado", "Nuevo" if i and j == 1 else "Actual")
            row.SetField("token", "valor de prueba")
            if i != 2:
                row.SetGeometry(ogr.CreateGeometryFromWkt("POINT(%d 2845000)" % (414000+j)))
            assert layer.CreateFeature(row) == 0
            row = None
        layer = None
    ds = None


def test(root):
    i18n._STATE["lang"] = "es"
    tools = QgisTools(None)
    hub = DataHub(tools)
    hub.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    hub.open_page("gdb")
    hub.show()
    path = root/"Prueba.gdb"
    driver = ogr.GetDriverByName("OpenFileGDB")
    if not driver or driver.GetMetadataItem("DCAP_CREATE") != "YES":
        hub.perform(lambda: hub.set_file("gdb", str(root)))
        assert ".gdb" in hub.status.text()
        hub.close()
        print("OK rechazo de entrada sin soporte de creación de geodatabases en el GDAL de prueba")
        return
    fixture(path, driver)
    hub.set_file("gdb", str(path))
    page = hub.files["gdb"]
    assert page["sheet"].count() == 3 and page["preview"].rowCount() == 3
    token = page["layer"].fields().indexOf("token")
    assert token >= 0 and page["preview"].item(0, token).text() == "••••"
    assert not hub.nav.currentItem().icon().isNull()
    for name in ("Campo_Enero", "Campo_Junio", "Lista"):
        page["sheet"].setCurrentText(name)
        hub.load_file("gdb")
        src = tools.project.mapLayersByName(name)[0]
        assert src.readOnly() and not src.startEditing()
    hub.load_file("gdb")
    assert len(tools.project.mapLayers()) == 3
    page["sheet"].setCurrentText("Campo_Enero")
    hub.copy_gdb()
    assert hub.format.currentData() == "gpkg" and not hub.selected.isChecked()
    dest = root/"copia.gpkg"
    with patch.object(QFileDialog, "getSaveFileName", return_value=(str(dest), "")):
        hub.save_copy()
    copy = QgsVectorLayer(str(dest), "copia", "ogr")
    assert copy.isValid() and copy.featureCount() == 3
    copy = None
    report = tools.registry.execute("compare_versions", dict(before="Campo_Enero", after="Campo_Junio",
                                                              key="folio", field="estado"))
    assert report["counts"]["atributo"] == 1 and "valor de prueba" not in str(report)
    hub.perform(lambda: hub.set_file("gdb", str(root)))
    assert not page["layer"] and not page["preview"].rowCount()
    hub.close()
    tools.project.clear()
    hub.deleteLater()
    QgsApplication.processEvents()
    print("OK geodatabase, lectura, tabla, privacidad, comparación y copia")


with TemporaryDirectory() as tmp:
    app = QgsApplication([], True, tmp)
    app.initQgis()
    try:
        test(Path(tmp))
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
