"""Simbología 3D al estilo ArcGIS Pro, con los renderizadores 3D nativos de QGIS.

Sólo depende de `core/symbol3d.py`, que guarda el 3D de las escenas de Owen: en una capa manda una de las dos configuraciones
y cada panel lee la que dejó el otro.

* ``engine``: opciones (un diccionario) → renderizador 3D de la capa.
* ``scene``: relieve, exageración vertical y luz de la vista 3D.
* ``lyrx``: lee las propiedades 3D de un ``.lyrx`` de ArcGIS Pro.
* ``lyrx_export``: agrega las propiedades 3D a la capa que escribe el exportador de ``.lyrx``.
* ``panel``: el panel (``Symbology3DPanel``).

Hay instalaciones de QGIS sin el módulo 3D: consulta ``available()`` antes de importar lo demás.
"""

import json

from ...core import symbol3d

#: Propiedad de la capa con las opciones 3D (JSON).
CONFIG_KEY = "simbologia_avanzada/3d"


def available():
    """``True`` si este QGIS se compiló con el módulo 3D."""
    try:
        import qgis._3d  # noqa: F401
    except ImportError:
        return False
    return True


def stored_options(layer):
    """Opciones 3D guardadas en la capa (solo las que cambian), o ``None``. No necesita el módulo 3D."""
    raw = layer.customProperty(CONFIG_KEY, "")
    if not raw:
        return symbol3d.to_advanced(symbol3d.saved(layer))
    try:
        data = json.loads(str(raw))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def used_fields(layer):
    """Campos que usan la extrusión y la elevación guardadas en la capa."""
    from qgis.core import QgsExpression

    options = stored_options(layer) or {}
    names = set()
    for key, active in (("expression", options.get("extrusion", "none") != "none"), ("elevation", True)):
        if active and options.get(key):
            names |= set(QgsExpression(options[key]).referencedColumns())
    return names
