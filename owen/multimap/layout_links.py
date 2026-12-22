"""Los layouts no pierden nada al cambiar de mapa.

QGIS, cuando una capa sale del registro del proyecto (y al cambiar de mapa salen todas las del mapa que se deja), la quita
también de los layouts: el mapa del layout se queda en blanco, el atlas se apaga y la tabla se vacía. Aquí se toma nota
de esos enlaces antes del cambio y se reponen después; la capa sigue viva, sólo está guardada.

- Mapa con capas fijas (los de `design_map`, el mapa con norma, los atlas…): conserva sus capas, su orden y sus estilos.
- Mapa que sigue al proyecto: se enlaza al mapa que se deja (si no, mostraría las capas del mapa nuevo).
- Mapa que sigue un tema: guarda lo que se ve y vuelve a seguir el tema cuando su mapa regresa.
- Leyenda automática: igual, se enlaza a su mapa. Las leyendas ya armadas no se tocan.
- Atlas y tablas de atributos: se vuelven a conectar a su capa.
"""

from qgis.core import (QgsLayoutFrame, QgsLayoutItemAttributeTable, QgsLayoutItemLegend, QgsLayoutItemMap,
                       QgsPrintLayout, QgsProject)

from .common import PROP, SKIP

THEME = "owen_map_theme"      # tema que seguía un mapa de layout mientras su mapa está guardado
HOME = "owen_map"             # mapa del proyecto donde se hizo el layout


def layouts():
    return list(QgsProject.instance().layoutManager().layouts())


def _maps_and_legends(layout):
    return ([i for i in layout.items() if isinstance(i, QgsLayoutItemMap)],
            [i for i in layout.items() if isinstance(i, QgsLayoutItemLegend)])


def _tables(layout):
    out = []
    for item in layout.items():
        if isinstance(item, QgsLayoutFrame):
            table = item.multiFrame()
            if isinstance(table, QgsLayoutItemAttributeTable) and table not in out:
                out.append(table)
    return out


def home(layout):
    return str(layout.customProperty(HOME, "") or "")


def set_home(layout, map_id):
    layout.setCustomProperty(HOME, map_id or "")


def settle(plugin, map_id):
    """Antes de dejar el mapa `map_id`: lo que en sus layouts sigue «al proyecto» queda enlazado a ese mapa."""
    info = plugin._get(map_id)
    if info is None:
        return
    for layout in layouts():
        if home(layout) not in ("", map_id):
            continue
        maps, legends = _maps_and_legends(layout)
        for item in maps:
            if item.customProperty(PROP, "") or item.customProperty(SKIP, "") or item.keepLayerSet():
                continue
            if item.followVisibilityPreset() and item.followVisibilityPresetName():
                continue
            crs, extent = item.crs(), item.extent()
            plugin._bind_map_item(item, info, zoom=False)
            if crs.isValid() and item.crs() != crs:      # tenía su propio SRC, distinto al del mapa
                item.setCrs(crs)
                item.zoomToExtent(extent)
        for item in legends:
            if item.customProperty(PROP, "") or item.customProperty(SKIP, "") or not item.autoUpdateModel():
                continue
            linked = item.linkedMap()
            if linked is not None and linked.keepLayerSet() and not linked.customProperty(PROP, ""):
                continue
            plugin._bind_legend(item, info)


def _theme_state(name):
    coll = QgsProject.instance().mapThemeCollection()
    if not coll.hasMapTheme(name):
        return [], {}
    return list(coll.mapThemeVisibleLayers(name)), dict(coll.mapThemeStyleOverrides(name))


def capture():
    """Todo lo que los layouts tienen enlazado a capas, para reponerlo después de sacar o meter capas al registro."""
    out = []
    for layout in layouts():
        for item in _maps_and_legends(layout)[0]:
            theme = item.followVisibilityPresetName() if item.followVisibilityPreset() else ""
            if theme:
                found, styles = _theme_state(theme)
            else:
                found, styles = list(item.layers()), dict(item.layerStyleOverrides())
            if found:
                out.append(("map", item, [l.id() for l in found], styles, theme))
        for table in _tables(layout):
            layer = table.vectorLayer()
            if layer is not None:
                out.append(("table", table, layer.id(), [c.clone() for c in table.columns()],
                            [c.clone() for c in table.sortColumns()]))
        if isinstance(layout, QgsPrintLayout):
            atlas = layout.atlas()
            if atlas.coverageLayer() is not None:
                out.append(("atlas", atlas, atlas.coverageLayer().id(), atlas.enabled(), atlas.currentFeatureNumber()))
    return out


def restore(records, find):
    """Repone los enlaces. `find(id)` da la capa, esté en el registro o guardada (None si ya no existe)."""
    project = QgsProject.instance()
    for rec in records:
        try:
            if rec[0] == "map":
                _kind, item, ids, styles, theme = rec
                if theme:
                    here = all(project.mapLayer(i) is not None for i in ids)
                    if here:
                        continue
                    item.setCustomProperty(THEME, theme)
                    item.setFollowVisibilityPreset(False)
                    item.setKeepLayerSet(True)
                    item.setKeepLayerStyles(True)
                elif [l.id() for l in item.layers()] == ids and dict(item.layerStyleOverrides()) == styles:
                    continue
                layers = [l for l in (find(i) for i in ids) if l is not None]
                item.setLayers(layers)
                if styles:
                    alive = {l.id() for l in layers}
                    item.setLayerStyleOverrides({k: v for k, v in styles.items() if k in alive})
                item.invalidateCache()
            elif rec[0] == "table":
                _kind, table, lid, columns, order = rec
                if table.vectorLayer() is None and find(lid) is not None:
                    table.setVectorLayer(find(lid))
                    table.setColumns(columns)
                    table.setSortColumns(order)
                    table.refreshAttributes()
            elif rec[0] == "atlas":
                _kind, atlas, lid, enabled, page = rec
                layer = find(lid)
                if layer is not None and (atlas.coverageLayer() is None or atlas.enabled() != enabled):
                    atlas.setCoverageLayer(layer)
                    atlas.setEnabled(enabled)
                    if enabled:
                        atlas.updateFeatures()
                        if page > 0:
                            atlas.seekTo(page)
        except RuntimeError:      # el elemento se borró mientras tanto
            continue
    _follow_themes_again()


def _follow_themes_again():
    """El mapa de un tema regresó: el layout vuelve a seguir el tema, como lo dejó la persona."""
    project = QgsProject.instance()
    coll = project.mapThemeCollection()
    for layout in layouts():
        for item in _maps_and_legends(layout)[0]:
            theme = str(item.customProperty(THEME, "") or "")
            if not theme or not item.layers() or any(project.mapLayer(l.id()) is None for l in item.layers()):
                continue
            item.removeCustomProperty(THEME)
            if coll.hasMapTheme(theme):
                item.setKeepLayerSet(False)
                item.setKeepLayerStyles(False)
                item.setFollowVisibilityPresetName(theme)
                item.setFollowVisibilityPreset(True)
