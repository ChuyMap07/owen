"""Crea un diseño nuevo. Las dos vistas tienen la misma escala y se pueden editar en QGIS."""
from ..core.map_pair import caption, frame
from ..core.i18n import tr
from ..core.result_review import _local
from .registry import Param, RISK_EDIT, ToolError


def register(qtools):
    @qtools.registry.tool("comparison_layout", "Prepara un diseño comparativo A3 de dos capas locales "
                          "en el SRC del proyecto con encuadre compartido, leyendas y fuente.",
                          [Param("left", "string", "capa izquierda"), Param("right", "string", "capa derecha"),
                           Param("title", "string", "título, hasta 70 caracteres"),
                           Param("source", "string", "créditos, hasta 110 caracteres")], risk=RISK_EDIT)
    def comparison_layout(left, right, title, source):
        from qgis.core import (QgsCoordinateTransform, QgsLayoutItemMap, QgsLayoutItemLegend,
                               QgsLayoutSize, QgsPrintLayout, QgsRectangle)
        from .layout_tools import _mm, _fit_legend, _LAST_CREATED
        from .normed_layout_tools import _place, _label, _legend_fonts, _to_tuple
        title, source = caption(title, 70), caption(source, 110)
        project = qtools.project
        crs = project.crs()
        layers, bounds = [], []
        for key in (left, right):
            layer = project.mapLayer(key)
            if layer is None:
                matches = project.mapLayersByName(key)
                layer = matches[0] if len(matches) == 1 else None
            if (not layer or not layer.isValid() or not _local(layer) or not layer.isSpatial()
                    or not crs.isValid() or not layer.crs().isValid() or layer in layers
                    or layer.extent().isNull()):
                raise ToolError("Elige dos capas locales distintas con extensión y SRC válidos.")
            caption(layer.name(), 80)
            transform = QgsCoordinateTransform(layer.crs(), crs, project)
            bounds.append(_to_tuple(transform.transformBoundingBox(layer.extent())))
            layers.append(layer)
        extent = QgsRectangle(*frame(bounds))
        manager = project.layoutManager()
        name = title
        suffix = 2
        while manager.layoutByName(name):
            name = "%s (%d)" % (title, suffix)
            suffix += 1
        layout = QgsPrintLayout(project)
        layout.initializeDefaults()
        layout.setName(name)
        layout.pageCollection().pages()[0].setPageSize(QgsLayoutSize(420, 297, _mm()))
        _label(layout, title, (12, 8, 396, 16), 23, True, "left", "Título")
        overflow = []
        for tag, x, layer in zip(("A", "B"), (12, 214), layers):
            label = tag + "   /   " + layer.name()
            _label(layout, label, (x, 28, 194, 14), 13, True, "left", "Panel "+tag)
            item = QgsLayoutItemMap(layout)
            item.setId("Mapa "+tag)
            layout.addLayoutItem(item)
            _place(item, (x, 43, 194, 161))
            item.setCrs(crs)
            # QGIS 3.28 puede iniciar con extensión vacía y devolver NaN para la escala.
            item.setExtent(extent)
            _place(item, (x, 43, 194, 161))
            item.setLayers([layer])
            item.setKeepLayerSet(True)
            item.setFrameEnabled(True)
            item.zoomToExtent(extent)
            legend = QgsLayoutItemLegend(layout)
            legend.setId("Leyenda "+tag)
            legend.setTitle("")
            legend.setLinkedMap(item)
            legend.setAutoUpdateModel(False)
            root = legend.model().rootGroup()
            root.removeAllChildren()
            root.addLayer(layer)
            _legend_fonts(legend)
            layout.addLayoutItem(legend)
            _fit_legend(layout, legend)
            size = legend.sizeWithUnits()
            if size.height() > 49 or size.width() > 194:
                overflow.append(tag)
            legend.setResizeToContents(False)
            _place(legend, (x, 208, 194, 49))
        _label(layout, tr("Fuente") + " · " + source, (12, 264, 396, 10), 11, False, "left", "Fuente")
        import math
        if not math.isfinite(item.scale()) or item.scale() <= 0:
            raise ToolError("Revisa las extensiones de ambas capas.")
        info = "%s   ·   1 : %s   ·   ↑ N" % (crs.authid() or crs.description(), format(round(item.scale()), ",").replace(",", " "))
        _label(layout, info, (12, 276, 396, 10), 11, True, "left", "Referencia")
        layout.refresh()
        if not manager.addLayout(layout):
            raise ToolError("No se pudo crear el diseño.")
        _LAST_CREATED[0] = name

        def remove():
            if manager.layoutByName(layout.name()) is layout:
                manager.removeLayout(layout)

        qtools._push_undo(name, remove)
        msg = tr("Diseño A3 creado. Revisa textos, leyendas, colores y escala antes de exportar.") + " " + name
        if overflow:
            msg += "\n" + tr("Amplía la leyenda de los paneles") + " " + ", ".join(overflow)
        return {"layout": name, "scale": item.scale(), "overflow": overflow, "message": msg}
