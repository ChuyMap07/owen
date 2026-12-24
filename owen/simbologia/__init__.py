"""Simbología avanzada: el panel de simbología al estilo de ArcGIS Pro, de Jesús Mora, dentro de Owen.

Viene del complemento Simbología Avanzada 0.53.0 (repositorio ChuyMap07/Simbolog-a-QGIS). Se conservan sus claves en las capas
(`simbologia_avanzada/…`) y el nombre de su proveedor de Procesos, así los proyectos y modelos hechos con el complemento suelto
siguen igual. El resto de Owen entra sólo por `core/symbology.py`.
"""

VERSION = "0.53.0"
COMMIT = "1ca37f8a3931ba21e6da253f42e4947bafbe17df"           # pragma: allowlist secret (es un commit): de aquí parte scripts/traer_simbologia.py


def _same_language():
    """Un solo idioma en todo Owen: el panel usa el de la configuración de Owen (que por omisión es el de QGIS)."""
    import os
    from ..core.i18n import lang
    os.environ.setdefault("SIMBOLOGIA_IDIOMA", lang())


_same_language()
