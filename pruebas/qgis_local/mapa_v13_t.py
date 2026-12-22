"""Render real de QGIS en memoria. Un receptor simulado captura únicamente el JPEG."""
import os
from pathlib import Path
import time
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from qgis.core import (QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer,
                       QgsRectangle)
from qgis.gui import QgsMapCanvas
from qgis.PyQt.QtCore import QCoreApplication, QEvent, Qt
from qgis.PyQt.QtGui import QImage
from qgis.PyQt.QtWidgets import QDialog
from owen.core.mobile import Session
from owen.ui.mobile_preview import MapPreview


def test():
    project = QgsProject.instance()
    layer = QgsVectorLayer("Polygon?crs=EPSG:32614", "Zona de prueba", "memory")
    f = QgsFeature()
    f.setGeometry(QgsGeometry.fromWkt("POLYGON((10 10,80 10,80 60,10 60,10 10))"))
    assert layer.dataProvider().addFeatures([f])[0]
    project.addMapLayer(layer)
    canvas = QgsMapCanvas()
    canvas.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    canvas.resize(1500, 980)
    canvas.setDestinationCrs(layer.crs())
    canvas.setLayers([layer])
    canvas.setExtent(QgsRectangle(0, 0, 100, 70))
    canvas.show()
    QgsApplication.processEvents()
    dialog = QDialog()
    now = [1000]
    s = dialog.session = Session(lambda: now[0])
    s.candidate = 42
    assert s.approve(remote=True)
    sent, notes = [], []
    dialog.reply = notes.append
    dialog.dock = SimpleNamespace(busy=False, iface=SimpleNamespace(mapCanvas=lambda: canvas))
    dialog.poller = SimpleNamespace(send_map=lambda uid, raw: sent.append((uid, raw)) or True)
    preview = MapPreview(dialog)
    preview.request()
    assert not preview.job and not sent
    s.share_map = True
    preview.request()
    end = time.monotonic()+10
    while preview.job and time.monotonic() < end:
        QgsApplication.processEvents()
        time.sleep(.01)
    assert not notes and len(sent) == 1 and sent[0][0] == 42, notes
    image = QImage.fromData(sent[0][1])
    assert not image.isNull() and max(image.width(), image.height()) <= 1200
    assert image.pixelColor(1, 1) != image.pixelColor(image.width()//2, image.height()//2)
    if os.environ.get("OWEN_CAP"):
        (Path(os.environ["OWEN_CAP"])/"vista13.jpg").write_bytes(sent[0][1])
    preview.request()
    assert len(notes) == 1 and not preview.job
    now[0] += 11
    with patch("owen.ui.mobile_preview._local", return_value=False):
        preview.request()
    assert len(notes) == 2 and not preview.job
    now[0] += 11
    preview.request()
    s.close()
    preview.cancel()
    QgsApplication.processEvents()
    assert not preview.job and len(sent) == 1
    dialog.close()
    dialog.deleteLater()
    QCoreApplication.sendPostedEvents(None, getattr(QEvent, "Type", QEvent).DeferredDelete)
    QgsApplication.processEvents()
    assert preview.job is None and len(sent) == 1
    canvas.setLayers([])
    canvas.close()


with TemporaryDirectory() as tmp:
    app = QgsApplication([], True, tmp)
    app.initQgis()
    try:
        test()
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
print("OK 1 BAD 0")
