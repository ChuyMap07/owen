def classFactory(iface):  # noqa: N802 - nombre requerido por QGIS
    from .plugin import CopilotoPlugin
    return CopilotoPlugin(iface)
