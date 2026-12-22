"""Verifica recorte exacto, vista, consulta sin escritura, guardado y deshacer en un perfil temporal."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace

from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry, QgsProject,
                       QgsRectangle, QgsVectorLayer)
from qgis.PyQt.QtCore import Qt
from owen.core import i18n
from owen.tools.qgis_tools import QgisTools
from owen.tools.zone_tools import zone
from owen.ui.zone_dialog import ZoneDialog


def test(root):
    i18n._STATE["lang"] = "es"
    tools = QgisTools(None)
    project = QgsProject.instance()
    canvas = SimpleNamespace(extent=lambda: QgsRectangle(-2000, -3000, 2000, 3000),
                             mapSettings=lambda: SimpleNamespace(destinationCrs=lambda: QgsCoordinateReferenceSystem("EPSG:3857")))
    _, box = zone(SimpleNamespace(iface=SimpleNamespace(mapCanvas=lambda: canvas), project=project), "canvas")
    assert 0.017 < box[2] < 0.019 and 0.026 < box[3] < 0.028
    layer = QgsVectorLayer("Polygon?crs=EPSG:4326", "Área de estudio", "memory")
    for wkt in ("POLYGON((-100 19,-98 19,-100 20,-100 19))", "POLYGON((-98 19,-98 20,-100 20,-98 19))"):
        f = QgsFeature()
        f.setGeometry(QgsGeometry.fromWkt(wkt))
        assert layer.dataProvider().addFeatures([f])[0]
    project.addMapLayer(layer)
    layer.selectByIds([next(layer.getFeatures()).id()])
    points = [dict(icaoId="T%d" % i, name=name, lon=x, lat=y, reportTime="2026-01-01T12:00Z",
                   rawOb="METAR T%d · %d °C" % (i, 16+i)) for i, (x, y, name) in enumerate(
                       [(-99.7, 19.4, "Estación Norte"), (-99.4, 19.2, "Estación Centro"), (-98.1, 19.9, "Fuera")])]
    dlg = ZoneDialog(tools)
    dlg.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    dlg.show()
    dlg.source.setCurrentIndex(dlg.source.findData("metar"))
    dlg.area.setCurrentIndex(dlg.area.findData(layer.id()))
    with patch("owen.tools.geocode_tools._get", return_value=json.dumps(points)) as get:
        dlg.query()
        assert dlg.table.rowCount() == 2 and dlg.add.isEnabled(), dlg.info.text()
        assert not list(Path(root).glob("**/*.geojson")) and len(project.mapLayers()) == 1
        QgsApplication.processEvents()
        if os.environ.get("OWEN_CAP"):
            assert dlg.grab().save(str(Path(os.environ["OWEN_CAP"])/"zonas12.png"))
        with patch("owen.tools.conabio_tools._root", return_value=root):
            dlg.publish()
        assert len(project.mapLayers()) == 2 and get.call_count == 1, dlg.info.text()
        assert "NOAA" in next(Path(root).glob("**/LEEME.txt")).read_text(encoding="utf-8")
        tools._undo[-1][1]()
        assert len(project.mapLayers()) == 1
        dlg.query()
        dlg.source.setCurrentIndex(0)
        assert not dlg.add.isEnabled() and dlg.review is None
    assert tools.registry.risk_of("search_zone") == "edit"
    with patch("owen.tools.geocode_tools._get", return_value="[]"):
        result = tools.registry.execute("search_zone", dict(source="metar", bbox=[1, 2, 3, 4]))
        assert result["count"] == 0
    dlg.close()


with TemporaryDirectory() as tmp:
    app = QgsApplication([], True, tmp)
    app.initQgis()
    try:
        test(tmp)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
print("OK 1 BAD 0")
