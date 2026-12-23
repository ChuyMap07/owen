"""Todo hilo de descarga cierra sus conexiones de GDAL antes de terminar (en Windows, si no, QGIS se congela)."""
import os
import sys
import threading
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
closed = []
gdal = types.ModuleType("osgeo.gdal")
gdal.VSICurlClearCache = lambda: closed.append(threading.get_ident())
sys.modules["osgeo.gdal"] = gdal
from owen.tools import background
from owen.tools.source_tools import _in_thread

ident = _in_thread(threading.get_ident)
assert closed == [ident] and ident != threading.get_ident(), closed
try:
    _in_thread(lambda: 1 / 0)
    raise SystemExit("no relanzó el error")
except ZeroDivisionError:
    pass
assert len(closed) == 2
gdal.VSICurlClearCache = lambda: 1 / 0           # cerrar nunca tapa el resultado
assert _in_thread(lambda: "listo") == "listo"
del sys.modules["osgeo.gdal"]
background.close_connections()                   # sin GDAL no hace nada
print("OK 5 BAD 0")
