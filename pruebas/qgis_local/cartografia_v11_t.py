"""Dos vistas alineadas, prueba del render y deshacer sin perder el primer diseño."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsFeature, QgsGeometry, QgsLayoutExporter,
                       QgsProject, QgsVectorLayer)
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QColor
from owen.core import settings, i18n
from owen.tools.qgis_tools import QgisTools
from owen.ui.automations import PairDialog


def test():
    i18n._STATE["lang"] = "es"
    tools = QgisTools(None)
    project = tools.project
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32614"))
    keys = []
    for i in range(2):
        layer = QgsVectorLayer("Polygon?crs=EPSG:32614", "Cobertura · %d" % (2020+i*4), "memory")
        for x, y in [(0, 0), (600, 200), (350, 600), (950, 520)][:3+i]:
            geom = QgsGeometry.fromWkt("POLYGON ((0 0, 180 250, 430 265, 420 110, 300 -40, 0 0))")
            geom.translate(450000+x, 2800000+y)
            row = QgsFeature()
            row.setGeometry(geom)
            assert layer.dataProvider().addFeatures([row])[0]
        layer.updateExtents()
        layer.renderer().symbol().setColor(QColor("#16745b"))
        project.addMapLayer(layer)
        keys.append(layer.id())
    dialog = PairDialog(tools)
    dialog.title.setText("Cobertura vegetal  /  2020 y 2024")
    dialog.source.setText("Datos sintéticos para la prueba de Owen")
    dialog.left.setCurrentIndex(1)
    dialog.right.setCurrentIndex(1)
    dialog.prepare()
    assert not dialog.proposal
    dialog.right.setCurrentIndex(2)
    dialog.prepare()
    step = dialog.proposal[0]
    assert tools.registry.risk_of(step.tool) == "edit"
    info = tools.registry.execute(step.tool, step.args)
    manager = project.layoutManager()
    layout = manager.layoutByName(info["layout"])
    assert layout.pageCollection().pages()[0].pageSize().width() == 420
    a,b = (layout.itemById("Mapa "+k) for k in "AB")
    assert a.extent() == b.extent() and abs(a.scale()-b.scale()) < 0.01
    assert [a.layers()[0].id(),b.layers()[0].id()] == keys
    image = QgsLayoutExporter(layout).renderPageToImage(0, QSize(1260,891))
    assert not image.isNull()
    if os.environ.get("OWEN_CAP"):
        image.save(str(Path(os.environ["OWEN_CAP"])/"mapa.png"))
    copy = tools.registry.execute(step.tool, step.args)
    assert copy["layout"] != info["layout"]
    tools.registry.execute("undo_last_change", {})
    assert manager.layoutByName(info["layout"]) and not manager.layoutByName(copy["layout"])
    print("OK A3, dos leyendas, misma escala, mismos límites, edición y deshacer")


with TemporaryDirectory() as folder:
    app = QgsApplication([], True, folder)
    app.initQgis()
    try:
        with patch.object(settings, "data_dir", return_value=folder):
            test()
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
