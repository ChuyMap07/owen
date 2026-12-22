"""Un layout con varios mapas del proyecto: título, cada mapa con su nombre, su escala y su leyenda."""

import math

from qgis.core import QgsLayoutItemLegend, QgsLayoutItemMap, QgsLayoutSize, QgsPrintLayout, QgsProject

from ..core.i18n import tr
from ..core.norma import nice_scale
from .common import PROP

MARGIN, GAP, HEAD, CAPTION = 12.0, 8.0, 14.0, 7.0


def grid(count, width, height):
    """(columnas, filas, ancho y alto de cada celda) para `count` mapas en una hoja, en mm."""
    cols = 1 if count == 1 else 2 if count <= 4 else 3
    rows = int(math.ceil(count / float(cols)))
    return (cols, rows, (width - 2 * MARGIN - GAP * (cols - 1)) / cols,
            (height - 2 * MARGIN - HEAD - GAP * (rows - 1)) / rows)


def build(plugin, chosen, title, legends=True, captions=True):
    """Crea y registra el layout. `chosen` son mapas del complemento, en orden. Devuelve el QgsPrintLayout."""
    from ..tools.layout_tools import _fit_legend, _mm
    from ..tools.normed_layout_tools import _label, _legend_fonts, _place
    project = QgsProject.instance()
    names = {l.name() for l in project.layoutManager().layouts()}
    name, n = title, 2
    while name in names:
        name, n = "%s %d" % (title, n), n + 1
    plugin._save_view()
    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName(name)
    width, height = (297.0, 210.0) if len(chosen) <= 2 else (420.0, 297.0)
    layout.pageCollection().page(0).setPageSize(QgsLayoutSize(width, height, _mm()))
    _label(layout, title, (MARGIN, MARGIN - 3, width - 2 * MARGIN, HEAD - 2), 18, True, "left", "Título")
    cols, _rows, cell_w, cell_h = grid(len(chosen), width, height)
    top = CAPTION if captions else 0.0
    strip = min(38.0, cell_h * 0.26) if legends else 0.0
    for k, info in enumerate(chosen):
        row, col = divmod(k, cols)
        x, y = MARGIN + col * (cell_w + GAP), MARGIN + HEAD + row * (cell_h + GAP)
        frame = (x, y + top, cell_w, cell_h - top - strip)
        item = QgsLayoutItemMap(layout)
        item.setId(info["name"])
        layout.addLayoutItem(item)
        _place(item, frame)
        item.setFrameEnabled(True)
        plugin._bind_map_item(item, info)
        if not item.crs().isGeographic():
            item.setScale(nice_scale(item.scale()) or item.scale())      # 1:50,000 y no 1:47,312
        if captions:
            label = _label(layout, info["name"], (x, y, cell_w * 0.68, top), 11, True, "left")
            label.setCustomProperty(PROP, info["id"])
            scale = _label(layout, "1:[%% format_number(item_variables('%s')['map_scale'], 0) %%]"
                           % info["name"].replace("'", "''"), (x + cell_w * 0.68, y, cell_w * 0.32, top), 9)
            _align_right(scale)
        if legends:
            legend = QgsLayoutItemLegend(layout)
            legend.setTitle("")
            legend.setLinkedMap(item)
            legend.setId(tr("Leyenda") + " · " + info["name"])
            layout.addLayoutItem(legend)
            _legend_fonts(legend)
            _place(legend, (x, frame[1] + frame[3] + 1.5, cell_w, strip - 1.5))
            plugin._bind_legend(legend, info)
            count = max(1, len(legend.model().rootGroup().findLayers()))
            for columns in range(1, 5):            # las columnas que hagan falta para que quepa bajo su mapa
                legend.setColumnCount(columns)
                legend.setSplitLayer(columns > count)
                _fit_legend(layout, legend)
                if legend.sizeWithUnits().height() <= strip - 1:
                    break
    project.layoutManager().addLayout(layout)
    layout.refresh()
    plugin._mark_project_dirty()
    return layout


def _align_right(label):
    from qgis.PyQt.QtCore import Qt
    flags = getattr(Qt, "AlignmentFlag", Qt)
    label.setHAlign(flags.AlignRight)
