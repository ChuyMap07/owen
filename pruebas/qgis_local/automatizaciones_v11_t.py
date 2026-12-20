"""Guarda una plantilla sin ids, prueba cancelación y ejecuta dos buffers desde el panel."""
import json
import os
import struct
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from osgeo import gdal, osr
from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsRasterLayer, QgsVectorLayer, Qgis
from qgis.PyQt.QtCore import Qt
from owen.core import settings, share, i18n, automations as A
from owen.tools.qgis_tools import QgisTools
from owen.ui.automations import Automations, STATE
from owen.ui.chat_dock import ChatDock


def show(widget):
    widget.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    widget.show()
    for _ in range(4):
        QgsApplication.processEvents()


def picture(widget, name):
    if os.environ.get("OWEN_FLOW_CAPTURE"):
        for _ in range(4):
            QgsApplication.processEvents()
        widget.grab().save(str(Path(os.environ["OWEN_FLOW_CAPTURE"])/(name + ".png")))


def terrain(folder):
    path = str(Path(folder) / "elevacion.tif")
    if hasattr(osr, "UseExceptions"):
        osr.UseExceptions()
    src = osr.SpatialReference()
    src.ImportFromEPSG(32614)
    data = gdal.GetDriverByName("GTiff").Create(path, 8, 8, 1, gdal.GDT_Float32)
    data.SetGeoTransform([500000, 10, 0, 2890100, 0, -10])
    data.SetProjection(src.ExportToWkt())
    data.GetRasterBand(1).WriteRaster(0, 0, 8, 8, struct.pack("64f", *[i % 8 * 10 for i in range(64)]))
    data = None
    layer = QgsRasterLayer(path, "Elevación")
    assert layer.isValid()
    QgsProject.instance().addMapLayer(layer)
    return layer


def apply_plan(dock):
    assert dock._pending
    dock._plan_card.b_run.click()
    for _ in range(60):
        QgsApplication.processEvents()
        if not dock.busy:
            break
    assert not dock.busy


def test(folder):
    from processing.core.Processing import Processing
    Processing.initialize()
    i18n._STATE["lang"] = "es"
    project = QgsProject.instance()
    tools = QgisTools(None)
    layers = []
    for i, name in enumerate(("Escuelas", "Centros de salud", "Parques")):
        layer = QgsVectorLayer("Point?crs=EPSG:32614", name, "memory")
        row = QgsFeature()
        row.setGeometry(QgsGeometry.fromWkt("POINT(%d 2885000)" % (564000 + 1100 * i)))
        assert layer.dataProvider().addFeatures([row])[0]
        layer.updateExtents()
        project.addMapLayer(layer)
        layers.append(layer)
    db = {}
    read = settings.get

    def pref(key, default=None):
        return db.get(key, default) if key == A.KEY else read(key, default)

    with patch.object(settings, "get", side_effect=pref), patch.object(settings, "set_", side_effect=db.__setitem__):
        dialog = Automations(tools)
        show(dialog)
        assert not dialog.preview.isEnabled()
        dialog.kind.setCurrentIndex(dialog.kind.findData("buffer"))
        dialog.distance.setValue(350)
        dialog.name.setText("Cobertura de servicios")
        for i in range(2):
            dialog.inputs.item(i).setCheckState(STATE.Checked)
        dialog.save.click()
        assert len(dialog.chosen()) == 2
        assert json.loads(db[A.KEY])["Cobertura de servicios"]["meters"] == 350
        assert all(l.id() not in db[A.KEY] and l.name() not in db[A.KEY] for l in layers)
        picture(dialog, "automatizaciones-v11")
        dialog.close()
        dialog = Automations(tools)
        dialog.saved.setCurrentIndex(1)
        assert dialog.distance.value() == 350 and not dialog.chosen()
        for i in range(2):
            dialog.inputs.item(i).setCheckState(STATE.Checked)
        dialog.prepare()
        steps = dialog.proposal
        assert [s.tool for s in steps] == ["verify_result", "buffer_layer"] * 2
        with patch.object(dialog, "confirm", return_value=False):
            dialog.remove()
        assert len(dialog.library) == 1
        with patch.object(dialog, "confirm", return_value=True):
            dialog.remove()
        assert not json.loads(db[A.KEY])
        db[A.KEY] = '{"x":{"kind":"sql"}}'
        dialog.reload()
        assert not dialog.save.isEnabled() and "sql" in db[A.KEY]
        dock = ChatDock(None, tools, lambda: None)
        dock.resize(450, 700)
        show(dock)
        dock.chat.clear()
        assert dock.flows.isVisible()
        with patch.object(dock, "_ask_model") as model, patch.object(dock, "_log_failure"):
            dock._prepare_automation(steps)
            assert dock._pending and len(project.mapLayers()) == 3
            picture(dock, "plan-automatizacion-v11")
            dock._plan_card.b_cancel.click()
            assert not dock.busy and len(project.mapLayers()) == 3
            # El plan caduca si hay un cambio antes de confirmar.
            dock._prepare_automation(steps)
            layers[2].setName("Escuelas")
            dock._plan_card.b_run.click()
            assert not dock.busy and not dock._checkpoint and len(project.mapLayers()) == 3
            from owen.ui.chat_view import describe_args
            assert layers[0].id()[-8:] in describe_args(steps[3].args)
            assert layers[2].id()[-8:] not in describe_args(steps[3].args)
            dock._prepare_automation(steps)
            apply_plan(dock)
            assert not dock.busy and not model.called
            assert len(project.mapLayers()) == 5 and len(tools.result_order) == 2, dock.chat.text()
            assert "4 de 4" in dock.chat.text()
            assert all(project.mapLayer(lid).featureCount() == 1 for lid in tools.result_order)
            assert all(l.featureCount() == 1 for l in layers)
            # La capa elegida por id sigue siendo la correcta aunque exista otra «Escuelas».
            out = project.mapLayer(tools.result_order[-1])
            geom = next(out.getFeatures()).geometry()
            assert geom.contains(next(layers[0].getFeatures()).geometry())
            assert not geom.contains(next(layers[2].getFeatures()).geometry())
            assert abs(geom.area() / (3.14159265 * 350 ** 2) - 1) < 0.01
            dock._prepare_automation(A.plan(dict(kind="project", epsg=4326), [layers[1].id()]))
            apply_plan(dock)
            assert not dock.busy and not model.called and len(project.mapLayers()) == 6
            assert project.mapLayer(tools.result_order[-1]).crs().authid() == "EPSG:4326"
            assert layers[1].crs().authid() == "EPSG:32614"
            dem = terrain(folder)
            relief = Automations(tools)
            relief.kind.setCurrentIndex(relief.kind.findData("terrain"))
            assert relief.inputs.count() == 1
            relief.inputs.item(0).setCheckState(STATE.Checked)
            assert relief.chosen() == [dem.id()]
            relief.percent.setChecked(True)
            relief.prepare()
            dock._prepare_automation(relief.proposal)
            apply_plan(dock)
            assert not model.called and len(project.mapLayers()) == 9, dock.chat.text()
            from owen.core.result_review import inspect
            slope = inspect(project.mapLayer(tools.result_order[-2]))["counts"]
            assert abs(slope["min"] - 100) < 0.1 and abs(slope["max"] - 100) < 0.1, slope
            assert inspect(project.mapLayer(tools.result_order[-1]))["counts"]["used"]
            n = len(project.mapLayers())
            dock._prepare_automation(A.plan(dict(kind="quality"), [layers[1].id(), dem.id()]))
            apply_plan(dock)
            assert not model.called and len(project.mapLayers()) == n
        dock.close()
    print("OK", Qgis.QGIS_VERSION, "guardar, reabrir, descartar, confirmar y probar capas homónimas, dos buffers, reproyección, relieve y calidad")


with TemporaryDirectory() as folder:
    app = QgsApplication([], True, folder)
    app.initQgis()
    sys.path.insert(0, os.environ.get("OWEN_PLUGINS", ""))
    try:
        with patch.object(settings, "data_dir", return_value=folder), patch.object(
                settings, "mode", return_value=settings.MODE_RULES), patch.object(share, "flush_async"):
            test(folder)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
