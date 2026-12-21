"""Catálogo de una geodatabase de archivos elegida en el panel de datos."""
import os
from pathlib import Path

INVALID = "Elige una carpeta .gdb local. No selecciones sus archivos internos."
UNAVAILABLE = "No se pudo leer la geodatabase con OpenFileGDB. Comprueba el formato y los permisos."


def local_folder(path):
    raw = str(path)
    if (not raw or "|" in raw or "://" in raw or raw.lower().startswith(("/vsi", "//", "\\\\"))
            or not raw.lower().endswith(".gdb") or not os.path.isabs(raw)):
        return False
    try:
        folder = Path(raw).resolve()
        return (not str(folder).startswith(("//", "\\\\")) and folder.suffix.lower() == ".gdb"
                and folder.is_dir())
    except (OSError, RuntimeError, ValueError):
        return False


def catalog(path):
    """Sólo enumera nombres. No envía objetos GDAL al hilo de QGIS."""
    if not local_folder(path):
        raise ValueError(INVALID)
    try:
        from osgeo import gdal
        ds = gdal.OpenEx(str(path), gdal.OF_VECTOR | gdal.OF_READONLY, allowed_drivers=["OpenFileGDB"])
        if ds is None:
            raise ValueError
        names = []
        for i in range(ds.GetLayerCount()):
            layer = ds.GetLayerByIndex(i)
            if layer is not None:
                name = layer.GetName()
                if name and "|" not in name and not name.lower().startswith(("gdb_", "sde_")):
                    names.append(name)
        return sorted(names, key=str.casefold)
    except Exception:
        raise ValueError(UNAVAILABLE) from None
