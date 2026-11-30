"""Contexto para cuando Owen trabaja dentro del diseñador de un layout (puro, sin QGIS).

El mismo texto se usa en ejecución (panel del diseñador) y en el entrenamiento, para que el modelo aprenda
exactamente lo que verá.
"""

MARKER = "EL USUARIO ESTÁ EN EL DISEÑADOR DEL LAYOUT"

_KIND_ES = {"map": "mapa", "legend": "leyenda", "scalebar": "barra de escala", "north": "norte",
            "label": "texto", "picture": "imagen", "other": "otro"}

GUIDE = ("En el diseñador, «el mapa» es el mapa DEL LAYOUT (no el lienzo):\n"
         "- escala del mapa, ajustarlo a una capa o acercarlo a un lugar → set_layout_map "
         "(scale; extent_layer; extent_layer+field+values para una entidad)\n"
         "- mover, agrandar, achicar u ocupar toda la hoja → move_layout_item "
         "(position, scale_percent, fill_page, width_mm/height_mm)\n"
         "- cambiar el texto de un título → set_layout_label_text; agregar textos → add_layout_label\n"
         "- agregar leyenda, escala, norte, imagen o cuadrícula → add_layout_legend, add_layout_scalebar, "
         "add_layout_north_arrow, add_layout_picture, add_map_grid\n"
         "- formas (rectángulo, círculo, triángulo, línea, flecha) o un recuadro alrededor de un elemento → "
         "add_layout_shape (shape, fill_color, stroke_color, position, around_item)\n"
         "- quitar → remove_layout_item; hoja → set_layout_page_size; exportar → export_layout\n"
         "No hace falta indicar 'layout'. No uses zoom_to_layer, zoom_to_features ni set_map_view_scale para el "
         "mapa del layout.")


def in_designer(context):
    return bool(context) and MARKER in context


def describe_item(item):
    """item: dict con id, kind, x_mm, y_mm, w_mm, h_mm y opcionalmente text/scale."""
    kind = _KIND_ES.get(item.get("kind"), item.get("kind") or "?")
    name = item.get("id") or ""
    extra = ""
    if item.get("text"):
        extra = " «%s»" % item["text"][:40]
    if item.get("scale"):
        extra += " escala 1:%s" % "{:,}".format(int(item["scale"]))
    return "%s%s%s (x %g, y %g, %g x %g mm)" % (kind, " '%s'" % name if name and name != kind else "", extra,
                                               item.get("x_mm", 0), item.get("y_mm", 0),
                                               item.get("w_mm", 0), item.get("h_mm", 0))


def designer_context(name, page_w=None, page_h=None, items=None):
    page = " Hoja de %g x %g mm." % (page_w, page_h) if page_w and page_h else ""
    if items is None:
        els = "desconocidos (consúltalos con list_layout_items)"
    else:
        els = "; ".join(describe_item(i) for i in items[:15]) if items else "ninguno (layout vacío)"
    return "%s '%s'.%s Elementos: %s.\n%s" % (MARKER, name, page, els, GUIDE)
