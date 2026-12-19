"""Señales del navegador simuladas en Qt 5 y Qt 6. La prueba no abre el SSN ni resuelve captchas."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from owen.core import ssn
from owen.ui.ssn_catalog import SSNCatalogDialog
from qgis.core import Qgis

CSV = ("Fecha,Hora,Magnitud,Latitud,Longitud,Profundidad,Referencia de localizacion\n"
       "2017-09-19,13:14:40,7.1,18.4,-98.72,57,Ejemplo\n")


class Signal:
    def connect(self, callback):
        self.run = callback


class Qt5:
    DownloadCompleted = 2

    def __init__(self, data, status=2):
        self.data = data
        self.status = status
        self.finished = Signal()

    def setPath(self, path):
        self.path = Path(path)

    def state(self):
        return self.status

    def accept(self):
        self.path.write_bytes(self.data.encode("utf8"))
        self.finished.run()


class Qt6(Qt5):
    class DownloadState:
        DownloadCompleted = 2

    def setDownloadDirectory(self, path):
        self.isFinishedChanged = self.finished
        self.folder = Path(path)

    def setDownloadFileName(self, name):
        self.path = self.folder/name

    def isFinished(self):
        return True


class Handler:
    query = ssn.catalog_query("2017-09-01", "2017-10-01", 4)
    path = None
    _active_download = None
    _download = SSNCatalogDialog._download
    _done = SSNCatalogDialog._done

    def _say(self, msg):
        self.status = msg

    def accept(self):
        pass


with TemporaryDirectory() as folder, patch("owen.ui.ssn_catalog.QTimer.singleShot") as timer:
    path = Path(folder)/ssn.FOLDER/ssn.CSV_FOLDER
    for item in [Qt6("<html>verificación</html>"), Qt5(""), Qt5(CSV, 3), Qt6(CSV.replace("2017","2016")),
                 Qt6(CSV.replace("Longitud","Otro"))]:
        handler = Handler()
        handler.dest_dir = str(path)
        handler._download(item)
        assert not handler.path and handler.error and not list(path.iterdir())
    assert not timer.called
    for i, item in enumerate([Qt5(CSV), Qt6(CSV)]):
        handler = Handler()
        handler.dest_dir = str(path)
        handler._download(item)
        assert Path(handler.path).parent == path and not handler.error
        records = ssn.find_local_csvs([str(path)])
        assert len(records) == i+1 and ssn.read_csv_meta(handler.path) == handler.query
        assert ssn.covering_csv(records, "2017-09-18", "2017-09-21", handler.query)
        assert not ssn.covering_csv(records, "2017-09-18", "2017-09-21", ssn.catalog_query("2017-09-18","2017-09-21",2))
        assert len(ssn.parse_ssn_csv(Path(handler.path).read_text(encoding="utf8"))) == 1
    assert timer.call_count == 2
    print("OK", Qgis.QGIS_VERSION, "Qt5 y Qt6, CSV, filtros, interrupción, HTML y copias anteriores")
