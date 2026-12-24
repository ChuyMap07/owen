"""Configuración de pytest.

Las pruebas que importan ``qgis`` se omiten automáticamente si QGIS no está instalado,
así las pruebas puras (clasificación, expresiones) pueden ejecutarse en cualquier lado.
"""

import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("SIMBOLOGIA_IDIOMA", "es")  # las pruebas comparan los textos en español

try:
    import qgis.core  # noqa: F401

    HAS_QGIS = True
except ImportError:
    HAS_QGIS = False

_APP = None


@pytest.fixture(scope="session")
def qgis_app():
    if not HAS_QGIS:
        pytest.skip("QGIS no está instalado")
    global _APP
    from qgis.core import QgsApplication

    if _APP is None:
        _APP = QgsApplication([], True)
        _APP.initQgis()
        try:                                      # QGIS 3.28: el material de un símbolo 3D se lee con otro nombre
            from qgis import _3d
            for kind in (_3d.QgsPolygon3DSymbol, _3d.QgsLine3DSymbol, _3d.QgsPoint3DSymbol):
                if not hasattr(kind, "materialSettings"):
                    kind.materialSettings = lambda self: self.material()
        except ImportError:
            pass
    return _APP


@pytest.fixture(autouse=True)
def slot_errors(monkeypatch):
    """Un error dentro de una señal de Qt cerraba Python sin decir cuál era; así falla solo esa prueba, con el error a la vista."""
    import traceback

    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *error: errors.append("".join(traceback.format_exception(*error))))
    yield
    assert not errors, "Error en una señal de Qt:\n" + "\n".join(errors)


@pytest.fixture(autouse=True)
def free_widgets():
    """Borra de verdad los paneles con ``deleteLater``: sin bucle de eventos se acumulaban y GitHub se quedaba sin memoria."""
    yield
    if _APP is not None:
        from qgis.PyQt.QtCore import QCoreApplication, QEvent

        QCoreApplication.sendPostedEvents(None, getattr(QEvent, "Type", QEvent).DeferredDelete)
        QCoreApplication.removePostedEvents(None)  # la cola sin atender hacía cada vez más lento borrar


def too_wide(dock, limit=360):
    """Pestañas que no caben y los controles que lo causan (en QGIS LTR de GitHub la letra es más ancha)."""
    from qgis.PyQt.QtWidgets import QWidget

    found = []
    for index in range(dock.tabs.count()):
        page = dock.tabs.widget(index)
        if page.minimumSizeHint().width() > limit:
            culprits = sorted(((child.minimumSizeHint().width(), type(child).__name__, child.property("text") or child.objectName())
                               for child in page.findChildren(QWidget) if not child.isHidden()), key=lambda c: -c[0])
            found.append((dock.tabs.tabToolTip(index), page.minimumSizeHint().width(), culprits[:12]))
    return found


def make_layer(geometry="Point", rows=None):
    """Capa en memoria: campos ``tipo`` (texto), ``zona`` (texto), ``pob`` y ``area`` (números)."""
    from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer

    layer = QgsVectorLayer(
        f"{geometry}?crs=EPSG:4326&field=id:integer&field=tipo:string&field=zona:string"
        "&field=pob:double&field=area:double",
        "prueba",
        "memory",
    )
    rows = rows or [
        (1, "A", "norte", 10, 2),
        (2, "B", "norte", 20, 4),
        (3, "A", "sur", 30, 5),
        (4, None, "sur", 45, 5),
        (5, "C", "sur", 80, 8),
        (6, "B", None, 120, 10),
        (7, "A", "norte", 200, 10),
        (8, "C", "este", 400, 20),
    ]
    features = []
    for index, row in enumerate(rows):
        feature = QgsFeature(layer.fields())
        feature.setAttributes(list(row))
        x, y = index % 4, index // 4
        if geometry == "Point":
            geom = QgsGeometry.fromPointXY(QgsPointXY(x, y))
        elif geometry == "LineString":
            geom = QgsGeometry.fromWkt(f"LINESTRING({x} {y}, {x + 0.8} {y + 0.5})")
        else:
            geom = QgsGeometry.fromWkt(f"POLYGON(({x} {y}, {x + 0.9} {y}, {x + 0.9} {y + 0.9}, {x} {y + 0.9}, {x} {y}))")
        feature.setGeometry(geom)
        features.append(feature)
    layer.dataProvider().addFeatures(features)
    layer.updateExtents()
    return layer


def make_raster(path, bands=1):
    """GeoTIFF de prueba de 100 × 50 px.

    * Banda 1: rampa de 0 a 99 de oeste a este (como un DEM en pendiente).
    * Banda 2: clases enteras 1, 2, 3 en franjas.
    * Banda 3: constante 50.
    El valor -9999 es "sin datos" en la esquina superior izquierda.
    """
    from osgeo import gdal, osr

    driver = gdal.GetDriverByName("GTiff")
    dataset = driver.Create(str(path), 100, 50, bands, gdal.GDT_Float32)
    dataset.SetGeoTransform((0, 1, 0, 50, 0, -1))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(3857)
    dataset.SetProjection(srs.ExportToWkt())
    for band_index in range(1, bands + 1):
        band = dataset.GetRasterBand(band_index)
        band.SetNoDataValue(-9999)
        rows = []
        for row in range(50):
            values = []
            for column in range(100):
                if band_index == 1:
                    value = float(column)
                elif band_index == 2:
                    value = float(1 + column // 34)
                else:
                    value = 50.0
                if row < 2 and column < 2:
                    value = -9999.0
                values.append(value)
            rows.append(values)
        import struct

        band.WriteRaster(0, 0, 100, 50, b"".join(struct.pack("100f", *r) for r in rows))
    dataset.FlushCache()
    dataset = None
    from qgis.core import QgsRasterLayer

    layer = QgsRasterLayer(str(path), "raster")
    assert layer.isValid()
    return layer


_EXIT_STATUS = 0


def pytest_sessionfinish(session, exitstatus):
    global _EXIT_STATUS
    _EXIT_STATUS = int(exitstatus)


def pytest_unconfigure(config):
    """Salida limpia con QGIS.

    En QGIS 4 el intérprete puede cerrarse con "segmentation fault" al liberar objetos de Qt
    después de que todas las pruebas pasaron. Este gancho corre cuando pytest ya imprimió
    todo el reporte (incluidos los fallos): se termina el proceso con el código real.
    """
    if _APP is None:
        return
    import sys

    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(_EXIT_STATUS)


def symbol_of(kind, layers):
    """El de Owen: ``QgsFillSymbol([capa])`` cierra el QGIS 3.28 de Ubuntu."""
    from owen.simbologia.compat import symbol_of as make
    return make(kind, layers)
