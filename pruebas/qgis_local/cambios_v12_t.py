"""Prueba el panel y la capa reversible con un inventario ficticio de puntos."""
from pathlib import Path
import os
from tempfile import TemporaryDirectory
from unittest.mock import patch

from qgis.core import QgsApplication, QgsProject, QgsVectorLayer, QgsFeature, QgsGeometry
from qgis.PyQt.QtCore import Qt
from owen.core import i18n
from owen.tools.qgis_tools import QgisTools
from owen.ui.data_hub import DataHub


def source(name, data, table=False):
    uri = "None?" if table else "Point?crs=EPSG:32614&"
    layer = QgsVectorLayer(uri + "field=folio:string&field=estado:string", name, "memory")
    batch = []
    for code, value, x in data:
        f = QgsFeature(layer.fields())
        f.setAttributes([code, value])
        if not table:
            f.setGeometry(QgsGeometry.fromWkt("POINT(%d %d)" % (x, 2750000 + (x % 3 - 1) * 72)))
        batch.append(f)
    assert layer.dataProvider().addFeatures(batch)[0]
    QgsProject.instance().addMapLayer(layer)
    return layer


def test():
    i18n._STATE["lang"] = "es"
    tools = QgisTools(None)
    project = tools.project
    a = source("Pozos · Enero", [("P-002", "Activo", 430221), ("P-003", "Revisión", 430482),
                               ("P-004", "Activo", 430003), ("P-005", "Inactivo", 430004),
                               ("P-006", "Activo", 430005)])
    b = source("Pozos · Junio", [("P-001", "Activo", 430000), ("P-003", "Activo", 430482),
                               ("P-004", "Activo", 430730), ("P-005", "Revisión", 431001),
                               ("P-006", "Activo", 430005)])
    hub = DataHub(tools)
    hub.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    hub.open_page("versions")
    hub.resize(854, 590)
    hub.show()
    p = hub.versions
    p.run.click()
    assert p.grid.rowCount() == 5 and p.create.isEnabled(), hub.status.text()
    assert not hub.nav.currentItem().icon().isNull()
    QgsApplication.processEvents()
    if os.environ.get("OWEN_CAP"):
        assert hub.grab().save(str(Path(os.environ["OWEN_CAP"])/"cambios-v12.png"))
    p.search.setText("p-003")
    assert p.grid.rowCount() == 1 and p.grid.item(0, 2).text() == "Revisión"
    p.kind.setCurrentIndex(p.kind.findData("alta"))
    assert not p.grid.rowCount()
    with patch.object(p, "confirm", return_value=False):
        p.create.click()
    assert len(project.mapLayers()) == 2 and p.create.isEnabled()
    with patch.object(p, "confirm", return_value=True):
        p.create.click()
    assert len(project.mapLayers()) == 3, hub.status.text()
    out = project.mapLayer(tools.result_order[-1])
    assert out.featureCount() == 5 and out.crs() == b.crs() and not p.create.isEnabled()
    records = {f["cambio"]: f for f in out.getFeatures()}
    assert records["baja"].geometry().asPoint().x() == 430221
    assert records["ambos"].geometry().asPoint().x() == 431001
    assert records["alta"]["clave"] == "P-001" and len(out.renderer().categories()) == 5
    if os.environ.get("OWEN_CAP"):
        from qgis.core import QgsMapRendererParallelJob, QgsMapSettings, QgsRectangle
        from qgis.PyQt.QtCore import QSize
        from qgis.PyQt.QtGui import QColor
        settings = QgsMapSettings()
        settings.setLayers([out])
        settings.setDestinationCrs(out.crs())
        settings.setBackgroundColor(QColor("#f3f6f8"))
        settings.setExtent(QgsRectangle(429900, 2749900, 431100, 2750100))
        settings.setOutputSize(QSize(900, 240))
        render = QgsMapRendererParallelJob(settings)
        render.start()
        render.waitForFinished()
        assert render.renderedImage().save(str(Path(os.environ["OWEN_CAP"])/"capa-v12.png"))
    tools.registry.execute("undo_last_change", {})
    assert len(project.mapLayers()) == 2
    p.run.click()
    fid = next(b.getFeatures()).id()
    assert b.dataProvider().changeAttributeValues({fid: {1: "Reparado"}})
    with patch.object(p, "confirm", return_value=True):
        p.create.click()
    assert "cambió" in hub.status.text() and len(project.mapLayers()) == 2, hub.status.text()
    p.run.click()
    p.key.setCurrentIndex(1)
    assert not p.create.isEnabled() and not p.grid.rowCount()
    assert tools.registry.risk_of("map_version_changes") == "edit"
    tables = [source("Tabla "+name, [("001", value, 0)], True) for name, value in [("A", None), ("B", "ok")]]
    args = dict(before=tables[0].id(), after=tables[1].id(), key="folio", field="estado")
    report = tools.registry.execute("map_version_changes", args)
    assert not project.mapLayer(report["layer_id"]).isSpatial()
    # El id de la capa es al azar y a veces trae «001»: se quita antes de buscar la clave.
    assert "001" not in str(report).replace(report["layer_id"], "")
    assert tools.registry.execute("undo_last_change", {})
    hub.close()
    assert p.review is None
    print("OK capa por clave, filtros de vista, confirmación, cambio de datos, geometría y deshacer")


with TemporaryDirectory() as folder:
    app = QgsApplication([], True, folder)
    app.initQgis()
    try:
        test()
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
