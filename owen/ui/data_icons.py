"""Iconos nativos de QGIS y de las aplicaciones instaladas. No se distribuyen logotipos."""
from functools import lru_cache
import os
from pathlib import Path
import sys

from qgis.core import QgsApplication
from qgis.PyQt.QtCore import QFileInfo, QProcess
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QFileIconProvider

THEME = {"postgres": "mIconPostgis", "pgadmin": "mActionAddPostgisLayer", "gdb": "mIconDbSchema",
         "excel": "mIconTableLayer", "gpkg": "mGeoPackage", "save": "mActionFileSaveAs",
         "csv": "mIconDelimitedText", "join": "mIconTableLayer", "versions": "mActionDuplicateLayer"}

# Servicios del teléfono y del proyecto: dibujo propio sobre un color, no su logotipo.
BADGES = {"qfield": ("phone_icon", "#4d9a2a"), "telegram": ("send_icon", "#2a8fcf"),
          "whatsapp": ("chat_icon", "#1fa855"), "sites": ("pin_icon", "#0d8f6b")}


@lru_cache(maxsize=2)
def installed(key):
    if key not in ("pgadmin", "excel"):
        return None
    if sys.platform == "win32":
        roots = [Path(os.environ[var]) for var in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)")
                 if os.environ.get(var)]
        for base in dict.fromkeys(roots):
            if not base.is_absolute():
                continue
            if key == "excel":
                choices = [base/"Microsoft Office"/p/"EXCEL.EXE"
                           for p in ("root/Office16", "Office16", "Office15")]
            else:
                choices = [base/"pgAdmin 4"/"runtime"/"pgAdmin4.exe"]
                pg = base/"PostgreSQL"
                versions = sorted((p for p in pg.glob("*") if p.name.isdecimal()),
                                  key=lambda p: int(p.name), reverse=True)
                choices.extend(p/"pgAdmin 4"/"runtime"/"pgAdmin4.exe" for p in versions)
            for path in choices:
                if path.is_file():
                    return str(path)
    if sys.platform == "darwin":
        app = "Microsoft Excel" if key == "excel" else "pgAdmin 4"
        path = Path("/Applications")/(app+".app")
        if path.is_dir():
            return str(path)
    elif key == "pgadmin":
        for path in ("/usr/pgadmin4/bin/pgadmin4", "/usr/bin/pgadmin4", "/usr/pgadmin4/runtime/pgadmin4"):
            if os.path.isfile(path) and os.access(path, os.X_OK):
                return path
    return None


def icon(key):
    if key in BADGES:
        from . import icons
        maker, color = BADGES[key]
        return icons.badge_icon(getattr(icons, maker), color, 48)
    path = installed(key)
    if path:
        native = QFileIconProvider().icon(QFileInfo(path))
        if not native.isNull():
            return native
    if key == "pgadmin":
        native = QIcon.fromTheme("pgadmin4")
        if not native.isNull():
            return native
    return QgsApplication.getThemeIcon("/"+THEME[key]+".svg")


def launch(key):
    """Sólo desde el clic en el panel. Nunca se envían rutas, usuarios ni datos de conexión."""
    path = installed(key)
    if not path:
        return False
    result = QProcess.startDetached("/usr/bin/open", [path]) if sys.platform == "darwin" else \
        QProcess.startDetached(path, [])
    return result[0] if isinstance(result, tuple) else bool(result)
