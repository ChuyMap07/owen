"""Reproyección en copias, exclusión en borde, empates, preferencias y revisión obsoleta."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from qgis.core import NULL, QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer
from qgis.PyQt.QtCore import Qt
from owen.core import i18n
from owen.ui.site_dialog import SiteDialog
from owen.tools.qgis_tools import QgisTools


def layer(name, kind, geometries, crs=32614):
    lyr = QgsVectorLayer(kind+"?crs=EPSG:%d&field=poblacion:integer" % crs, name, "memory")
    features = []
    for wkt, value in geometries:
        f = QgsFeature(lyr.fields())
        f.setAttributes([value])
        f.setGeometry(QgsGeometry.fromWkt(wkt))
        features.append(f)
    assert lyr.dataProvider().addFeatures(features)[0]
    QgsProject.instance().addMapLayer(lyr)
    return lyr


def test(tmp):
    i18n._STATE["lang"] = "es"
    tools = QgisTools(None)
    project = tools.project
    path = Path(tmp)/"piloto.qgs"
    path.touch()
    project.setFileName(str(path))
    sites = layer("Alternativas", "Point", [("Point(%d %d)" % (500000+x, y), d)
                                          for x, y, d in [(20, 30, 900), (150, 15, 1600), (50, 20, 620),
                                                          (240, 50, 3000), (110, 30, 2500)]])
    service = layer("Clínicas", "Point", [("Point(-99 0)", 0)], 4326)
    roads = layer("Carreteras", "LineString", [("LineString(499900 0,501000 0)", 0)])
    mask = layer("Inundación", "Polygon", [("Polygon((500240 10,500300 10,500300 70,500240 70,500240 10))", 0)])
    memory = {}
    with patch("owen.ui.site_dialog.settings.get", side_effect=memory.get), patch(
            "owen.ui.site_dialog.settings.set_", side_effect=memory.__setitem__):
        dlg = SiteDialog(tools)
        dlg.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
        dlg.show()
        for box, l in zip(dlg.boxes, (sites, service, roads, mask)):
            box.setCurrentIndex(box.findData(l.id()))
        dlg.weights[0].setValue(50)
        assert not dlg.evaluate.isEnabled()
        dlg.weights[1].setValue(25)
        dlg.remember.setChecked(True)
        dlg.run()
        assert dlg.add.isEnabled(), dlg.info.text()
        rows = dlg.reviewed[1]
        assert rows[-1].excluded and rows[-1].score is None
        assert abs(rows[0].service - sum(v**2 for v in (rows[0].xy[0]-500000, rows[0].xy[1]))**0.5) < 0.01
        assert rows[0].road == rows[0].xy[1]
        again = SiteDialog(tools)
        assert again.weights[0].value() == 50
        QgsApplication.processEvents()
        if os.environ.get("OWEN_CAP"):
            assert dlg.grab().save(str(Path(os.environ["OWEN_CAP"])/"sitios13.png"))
        assert dlg.table.item(0, 7).text() == "6 / 7" and "1 de 6" in dlg.finding.text()
        dlg.toggle.click()
        assert dlg.views.currentWidget() == dlg.scenarios and dlg.scenarios.rowCount() == 7
        assert dlg.scenarios.item(0, 1).text() == "50 / 25 / 25"
        QgsApplication.processEvents()
        if os.environ.get("OWEN_CAP"):
            assert dlg.grab().save(str(Path(os.environ["OWEN_CAP"])/"escenarios13.png"))
        dlg.step.setValue(60)
        assert not dlg.reviewed and not dlg.add.isEnabled() and dlg.scenarios.rowCount() == 0
        dlg.run()
        assert dlg.scenarios.rowCount() == 1 and "un escenario" in dlg.finding.text(), (
            dlg.info.text(), dlg.finding.text(), dlg.step.value())
        dlg.step.setValue(10)
        dlg.run()
        fid = next(sites.getFeatures()).id()
        assert sites.dataProvider().changeAttributeValues({fid: {0: 2350}})
        dlg.publish()
        assert not dlg.add.isEnabled() and len(project.mapLayers()) == 4
        dlg.run()
        dlg.publish()
        assert dlg.result_text and len(project.mapLayers()) == 5, dlg.info.text()
        out = project.mapLayer(tools.result_order[-1])
        assert out.featureCount() == 5 and out.crs() == sites.crs()
        assert sum(f["excluido"] for f in out.getFeatures()) == 1
        records = list(out.getFeatures())
        assert out.renderer().classAttribute() == "grupo"
        assert {c.value() for c in out.renderer().categories()} == {f["grupo"] for f in records}
        metadata = json.loads(out.customProperty("owen/escenarios"))
        assert len(metadata["scenarios"]) == 7 and metadata["step"] == 10
        for f in records:
            if f["excluido"]:
                assert f["grupo"] == "excluido" and f["primero"] == NULL and f["casos"] == NULL
            else:
                assert f["mejor"] <= f["orden"] <= f["peor"] and f["casos"] == 7
                assert f["pts_min"] <= f["puntos"] <= f["pts_max"]
                assert f["primero"] == sum(f["fid_origen"] in s["leaders"] for s in metadata["scenarios"])
        tools._undo[-1][1]()
        assert len(project.mapLayers()) == 4
        project.setFileName("")
        fresh = SiteDialog(tools)
        assert fresh.weights[0].value() == 40


with TemporaryDirectory() as tmp:
    app = QgsApplication([], True, tmp)
    app.initQgis()
    try:
        test(tmp)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
print("OK 1 BAD 0")
