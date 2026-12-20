import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from qgis.core import QgsApplication
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QMessageBox
from owen.core import settings, i18n, practice_progress as P
from owen.ui.practice_progress import Practice


with TemporaryDirectory() as tmp:
    app = QgsApplication([], True, tmp)
    app.initQgis()
    i18n._STATE["lang"] = "es"
    db = {}
    with patch.object(settings, "get", side_effect=db.get), patch.object(settings, "set_", side_effect=db.__setitem__):
        dialog = Practice()
        dialog.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
        dialog.show()
        dialog.value.setText("nan")
        dialog.submit.click()
        assert not db
        dialog.value.setText(str(dialog.expected).replace(".", ","))
        dialog.submit.click()
        assert P.read(db[P.KEY]) == {"scale": 1}
        assert not dialog.submit.isEnabled()
        QgsApplication.processEvents()
        if os.environ.get("OWEN_CAP"):
            dialog.grab().save(str(Path(os.environ["OWEN_CAP"])/"practica.png"))
        dialog.close()
        dialog = Practice()
        assert dialog.current == "cells"
        dialog.topic.setCurrentIndex(dialog.topic.findData("scale"))
        dialog.value.setText("-1")
        dialog.submit.click()
        assert dialog.levels["scale"] == 0 and "esperada" in dialog.comment.text()
        with patch.object(QMessageBox, "question", return_value=getattr(QMessageBox, "StandardButton", QMessageBox).Yes):
            dialog.reset()
        assert db == {P.KEY: ""}
        dialog.close()
        print("OK práctica, repaso, puntuación sin duplicados, reapertura y borrado")
    app.exitQgis()
