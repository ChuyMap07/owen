"""Ayudas de las pruebas dentro de la ventana real de QGIS (varios mapas con pestañas)."""
import qgis.utils


def enum(cls, group, name):
    return getattr(getattr(cls, group, cls), name)


def encender():
    """Carga Owen como lo hace QGIS al arrancar; las pestañas vienen encendidas."""
    if "owen" not in qgis.utils.plugins:
        qgis.utils.loadPlugin("owen")
        qgis.utils.startPlugin("owen")
    return mapas() is not None


def mapas():
    from owen.core import maps
    return maps.manager()
