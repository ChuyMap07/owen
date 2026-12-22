"""Verificación con QGIS, revisiones obsoletas y SRC en metros."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer
from qgis.PyQt.QtCore import Qt
from owen.core import i18n
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError
from owen.ui.data_hub import DataHub
from owen.ui.shift_dialog import ShiftDialog


def source(name, crs, delta=0):
    layer = QgsVectorLayer("Point?crs=EPSG:%d&field=folio:string" % crs, name, "memory")
    rows = []
    for i, (x, y) in enumerate(((3, 4), (12, -5), (0, 0), (0, 2))):
        f = QgsFeature(layer.fields())
        f.setAttributes(["P-00%d" % (i+1)])
        if i != 3 or delta:
            f.setGeometry(QgsGeometry.fromWkt("POINT(%d %d)" % (430000+i*10+x*delta, 2750000+y*delta)))
        rows.append(f)
    assert layer.dataProvider().addFeatures(rows)[0]
    QgsProject.instance().addMapLayer(layer)
    return layer


def test():
    i18n._STATE["lang"] = "es"
    tools = QgisTools(None)
    a, b = source("Control inicial", 32614), source("Control final", 32614, 1)
    args = dict(before=a.id(), after=b.id(), key="folio")
    run = tools.registry.execute
    assert tools.registry.risk_of("map_point_shifts") == "edit"
    assert tools.registry.risk_of("measure_point_shifts") == "read"
    info = run("measure_point_shifts", dict(args, threshold_m=5))
    assert info["counts"]["moved"] == 1 and info["counts"]["missing"] == 1 and "P-002" not in str(info)
    assert not run("map_point_shifts", dict(args, threshold_m=13)).get("layer_id")
    hub = DataHub(tools)
    hub.open_page("versions")
    dlg = ShiftDialog(hub, dict(args))
    dlg.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    dlg.show()
    dlg.threshold.setValue(2)
    dlg.measure()
    QgsApplication.processEvents()
    assert dlg.grid.rowCount() == 2 and dlg.grid.item(0, 0).text() == "P-002", dlg.info.text()
    if os.environ.get("OWEN_CAP"):
        assert dlg.grab().save(str(Path(os.environ["OWEN_CAP"])/"mediciones12.png"))
    dlg.threshold.setValue(5)
    assert not dlg.add.isEnabled() and not dlg.review
    dlg.measure()
    assert dlg.add.isEnabled()
    first = next(f for f in b.getFeatures() if f["folio"] == "P-002")
    assert b.dataProvider().changeGeometryValues({first.id(): QgsGeometry.fromWkt("POINT(430010 2750008)")})
    dlg.add.click()
    assert "cambió" in dlg.info.text() and len(tools.project.mapLayers()) == 2
    dlg.measure()
    dlg.add.click()
    layer = tools.project.mapLayer(tools.result_order[-1])
    assert layer.featureCount() == 1 and layer.crs() == a.crs()
    row = next(layer.getFeatures())
    assert row["dist_m"] == row["norte_m"] == 8 and row["azimut"] == 0
    assert [p.y() for p in row.geometry().asPolyline()] == [2750000, 2750008]
    run("undo_last_change", {})
    assert len(tools.project.mapLayers()) == 2
    for epsg in (4326, 2263):
        c, d = source("A", epsg), source("B", epsg, 1)
        for ref in (a, c):
            try:
                run("map_point_shifts", dict(args, threshold_m=0, before=ref.id(), after=d.id()))
                raise AssertionError
            except ToolError:
                pass
    hub.close()
    print("OK umbral, desplazamientos XY, orden, revisión, deshacer, grados y pies")


with TemporaryDirectory() as tmp:
    app = QgsApplication([], True, tmp)
    app.initQgis()
    try:
        test()
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
