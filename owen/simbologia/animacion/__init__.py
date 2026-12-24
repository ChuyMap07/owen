"""Animación de mapas: fotogramas clave, símbolos animados, viento y exportación de video.

Paquete **independiente**: no importa nada de ``core`` ni de ``ui``, para poder pasarlo a otro complemento.
Del resto del plugin solo usa el arranque: ``plugin.py`` crea un ``AnimationTool`` y llama a ``install`` y ``unload``.

* ``model``: fotogramas clave, transiciones e interpolación (Python puro, sin QGIS).
* ``sources``: crear fotogramas desde marcadores, una línea o el controlador temporal.
* ``render``: dibujar un instante de la animación en una imagen.
* ``export``: secuencia de imágenes, AVI (sin programas externos), MP4 y GIF.
* ``symbols``: símbolos animados con propiedades definidas por datos.
* ``morph``: transformar una geometría en otra.
* ``wind``: líneas de flujo animadas desde un ráster de viento.
* ``dock``: el panel.
"""

from .tool import AnimationTool  # noqa: F401
