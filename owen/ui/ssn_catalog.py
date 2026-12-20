"""Ventana del catálogo oficial del SSN (2.41.1).

El catálogo de sismos del SSN (www2.ssn.unam.mx:8080/catalogo/) pide resolver un reCAPTCHA. Owen abre la página
DENTRO de QGIS, llena el formulario (periodo, magnitud, profundidad, estados, salida CSV) y le pide al usuario sólo el
captcha. Al resolverlo, Owen pulsa «Buscar», baja el CSV que genera el SSN y la herramienta sigue sola.

`fetch_catalog(query, dest_dir, parent)` → ruta del CSV o None (cancelado / sin QtWebEngine / el SSN no lo dio).
`available()` dice si QGIS trae QtWebEngine.
"""
import os
import csv
from uuid import uuid4

from qgis.PyQt.QtCore import QUrl, QTimer
from qgis.PyQt.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from ..core import ssn
from ..core.i18n import tr


def _web():
    """(QWebEngineView, QWebEngineProfile, QWebEnginePage) o None si QGIS no trae QtWebEngine."""
    try:
        from qgis.PyQt.QtWebEngineWidgets import QWebEngineView
    except Exception:  # noqa: BLE001
        return None
    try:
        from qgis.PyQt.QtWebEngineCore import QWebEngineProfile, QWebEnginePage
    except Exception:  # noqa: BLE001
        try:
            from qgis.PyQt.QtWebEngineWidgets import QWebEngineProfile, QWebEnginePage
        except Exception:  # noqa: BLE001
            return None
    return QWebEngineView, QWebEngineProfile, QWebEnginePage


def available():
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen" or os.environ.get("OWEN_NO_WINDOWS"):
        return False
    return _web() is not None


_PROFILE = []


def _profile(QWebEngineProfile):
    """Un perfil propio y persistente: las cookies del SSN y de Google se conservan (el captcha suele ser más fácil)."""
    if not _PROFILE:
        prof = QWebEngineProfile("owen_ssn")
        try:
            from ..core import settings
            base = os.path.join(settings.data_dir(), "navegador_ssn")
            os.makedirs(base, exist_ok=True)
            prof.setPersistentStoragePath(base)
            prof.setCachePath(os.path.join(base, "cache"))
        except Exception:  # noqa: BLE001
            pass
        _PROFILE.append(prof)
    return _PROFILE[0]


class SSNCatalogDialog(QDialog):
    def __init__(self, query, dest_dir, parent=None):
        super().__init__(parent)
        QWebEngineView, QWebEngineProfile, QWebEnginePage = _web()
        self.query = query
        self.dest_dir = dest_dir
        self.path = None
        self.error = ""
        self._submitted = False
        self._loaded_once = False
        self._downloading = False
        self._active_download = None
        self.setWindowTitle(tr("Catálogo del Servicio Sismológico Nacional"))
        self.resize(1000, 760)
        lay = QVBoxLayout(self)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setStyleSheet("padding:8px; border-radius:6px; background:#fff4d6; color:#3a2a00; font-size:13px;")
        lay.addWidget(self.info)
        prof = _profile(QWebEngineProfile)
        try:
            prof.downloadRequested.disconnect()
        except Exception:  # noqa: BLE001
            pass
        prof.downloadRequested.connect(self._download)
        self.page = QWebEnginePage(prof, self)
        self.view = QWebEngineView(self)
        self.view.setPage(self.page)
        lay.addWidget(self.view, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.cancel_btn = QPushButton(tr("Cancelar"))
        self.cancel_btn.clicked.connect(self.reject)
        row.addWidget(self.cancel_btn)
        lay.addLayout(row)
        self.page.loadStarted.connect(self._started)
        self.page.loadFinished.connect(self._finished)
        self._say(tr("Abro el catálogo del SSN…"))
        self.view.load(QUrl(ssn.CATALOG_PAGE))

    # ------------------------------------------------------------------ pasos
    def _say(self, text):
        self.info.setText(text)

    def _started(self):
        if self._loaded_once:
            self._submitted = True
            self._say(tr("El SSN está buscando los sismos…"))

    def _finished(self, ok):
        if not ok:
            self._say(tr("La página del SSN no cargó. Revisa tu Internet y vuelve a intentarlo, o cancela para usar EMSC."))
            return
        self._loaded_once = True
        self.page.runJavaScript("(typeof csvPath === 'undefined' || csvPath === null) ? '' : String(csvPath)",
                                self._csv_path)

    def _csv_path(self, value):
        value = (value or "").strip()
        if value and value != "null":
            self._fetch(value)
            return
        if self._submitted:
            self._say(tr("El SSN no generó el archivo. Revisa el aviso en la página (a veces el periodo es muy "
                         "grande); puedes cambiar los datos y volver a resolver el captcha."))
        self.page.runJavaScript(ssn.form_script(self.query), self._filled)

    def _filled(self, result):
        if result == "ok":
            q = self.query
            bits = ["%s → %s" % (q["start"], q["end"])]
            if q.get("min_mag") is not None:
                bits.append("M≥%g" % q["min_mag"])
            if q.get("states"):
                bits.append(", ".join(q["states"]))
            self._say("<b>%s</b> %s<br>%s" % (
                tr("Sólo resuelve el captcha («No soy un robot»)."),
                tr("Owen ya llenó la búsqueda (%s); al resolverlo, busca y baja el CSV solo.") % " · ".join(bits),
                tr("Si quieres, puedes cambiar los datos en la página antes de resolverlo.")))
        elif not self._submitted:
            self._say(tr("No reconozco el formulario del SSN (quizá cambió la página). Llénalo tú, elige «CSV», "
                         "resuelve el captcha y pulsa Buscar: Owen toma el archivo solo."))

    def _fetch(self, csv_name):
        if self._downloading:
            return
        self._downloading = True
        self._say(tr("Bajo el CSV del SSN…"))
        url = QUrl(ssn.CATALOG_PAGE + "csv/" + csv_name)
        try:
            self.page.download(url, ssn.catalog_name(self.query))
        except TypeError:
            self.page.download(url)

    def _download(self, item):
        """Cualquier descarga de la página (la que pide Owen o el botón «Descargar CSV» del SSN)."""
        if self._active_download is not None or self.path:
            item.cancel()
            return
        try:
            os.makedirs(self.dest_dir, exist_ok=True)
        except OSError:
            item.cancel()
            self._downloading = False
            self._say(tr("Revisa los permisos de la carpeta de descargas."))
            return
        self._active_download = item
        # El navegador sólo escribe en un archivo provisional. Se conservan los CSV anteriores.
        name = "descarga_"+uuid4().hex+".part"
        target = os.path.join(self.dest_dir, name)
        self._downloading = True
        if hasattr(item, "setDownloadDirectory"):          # Qt 6
            item.setDownloadDirectory(self.dest_dir)
            item.setDownloadFileName(name)
            item.isFinishedChanged.connect(lambda it=item, t=target: self._done(it, t))
        else:                                               # Qt 5
            item.setPath(target)
            item.finished.connect(lambda it=item, t=target: self._done(it, t))
        item.accept()

    def _done(self, item, target):
        if hasattr(item, "isFinished") and not item.isFinished():
            return
        if self.path or self._active_download is not item:
            return
        self._active_download = None
        final = os.path.join(self.dest_dir, ssn.catalog_name(self.query))
        if os.path.exists(final) or os.path.exists(final+".owen.json"):
            final = os.path.splitext(final)[0]+"_"+uuid4().hex[:12]+".csv"
        try:
            if hasattr(item, "state"):
                enum = getattr(type(item), "DownloadState", type(item))
                if item.state() != enum.DownloadCompleted:
                    raise ssn.SSNError("Descarga interrumpida.")
            ssn.verify_download(target, self.query)
            # Primero guardar los filtros para que el lector nunca vea un catálogo parcial como si fuera nacional.
            ssn.write_csv_meta(target, self.query)
            os.replace(target+".owen.json", final+".owen.json")
            try:
                os.replace(target, final)
            except OSError:
                os.remove(final+".owen.json")
                raise
        except (OSError, ValueError, IndexError, csv.Error, ssn.SSNError):
            self._downloading = False
            self.error = tr("No se recibió un CSV válido del SSN para el periodo solicitado.")
            self._say(self.error + " " + tr("Vuelve a resolver el captcha o cancela para usar EMSC."))
            return
        finally:
            for temp in (target, target+".owen.json"):
                try:
                    os.remove(temp)
                except OSError:
                    pass
        self.path = final
        self.error = ""
        self._say(tr("Listo: CSV guardado. Sigo con los sismos…"))
        QTimer.singleShot(300, self.accept)


def fetch_catalog(query, dest_dir, parent=None):
    """Abre la ventana y espera (el resto de QGIS sigue respondiendo). Devuelve la ruta del CSV o None."""
    if not available():
        return None
    if parent is None:
        try:
            from qgis.utils import iface
            parent = iface.mainWindow() if iface else None
        except Exception:  # noqa: BLE001
            parent = None
    dlg = SSNCatalogDialog(query, dest_dir, parent)
    dlg.exec()
    path = dlg.path
    dlg.deleteLater()
    return path
