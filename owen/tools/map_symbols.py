"""Las simbologías de Simbología avanzada (punto de cruz, grabado en madera, oleaje…) dentro de un mapa con diseño. Se aplican a la copia
de la capa que usa `design_map` para guardar el estilo de ese mapa: la capa del proyecto no cambia."""

from qgis.core import QgsCategorizedSymbolRenderer, QgsRendererCategory, QgsVectorLayer

from ..core import map_style as S
from ..simbologia.compat import geometry_kind
from ..simbologia.core import recipes
from . import map_effects as FX
from .registry import ToolError

# papel de la capa que le queda a cada simbología cuando no se dice cuál
_FOR = {"oleaje": ("water",), "costa": ("water",), "rio": ("river",), "cometa": ("river", "road"), "borde": ("road",), "achurado": ("contour",),
        "arboles": ("green",)}

# en una hoja las figuras repetidas van más chicas que en la pantalla, para que se lea el contorno de cada polígono
_SIZE = {"cruz": .42, "rayado": .55, "banda": .6, "montanas": .6, "cerros": .6, "arboles": .7}


def choose(qtools, symbols, visible):
    """{id de capa: simbología}. Sin capa dicha, la primera visible a la que le sirva."""
    out = {}
    vectors = [ly for ly in visible if isinstance(ly, QgsVectorLayer) and ly.renderer() is not None]
    for key, ref in symbols:
        kinds = S.SYMBOLS[key][0].split()
        title = recipes.CATALOG[key][0]
        if ref:
            layer = qtools.resolve_layer(ref, vector=True)
            if layer not in vectors:
                raise ToolError("«%s» no está a la vista: enciéndela y te hago el mapa." % layer.name())
            if geometry_kind(layer) not in kinds:
                fits = [recipes.CATALOG[k][0] for k, v in S.SYMBOLS.items() if geometry_kind(layer) in v[0].split()]
                raise ToolError("«%s» no sirve para «%s». Para esa capa puedes usar: %s." % (title, layer.name(), ", ".join(fits)))
        else:
            able = [ly for ly in vectors if geometry_kind(ly) in kinds and ly.id() not in out]
            able.sort(key=lambda ly: (S.role_of(ly.name()) not in _FOR.get(key, ()), kinds.index(geometry_kind(ly))))
            if not able:
                raise ToolError("Para «%s» hace falta una capa visible de %s." % (title, " o ".join(
                    {"polygon": "polígonos", "line": "líneas", "point": "puntos"}[x] for x in kinds)))
            layer = able[0]
        out[layer.id()] = key
    return out


def dress(clone, key, st, k, plain, wada):
    """Pone la simbología en `clone`. `plain`: la capa no tenía colores elegidos. Devuelve True si repartió colores entre vecinos (en la
    leyenda cuentan como uno solo)."""
    k *= _SIZE.get(key, 1.0)
    own = recipes.CATALOG[key][2]
    r = clone.renderer()
    chosen = r.symbol().color().name() if r.type() == "singleSymbol" and r.symbol() is not None and not plain else None
    role = S.role_of(clone.name())
    if S.SYMBOLS[key][2] and plain and role not in ("water", "building", "limit"):
        colors = st["fills"][:4] if wada else [_ink(c, key) for c in st["fills"][:4]]
        groups = FX.neighbor_groups(clone, len(colors)) if len(colors) > 1 else None
        if groups:
            expression = "CASE " + " ".join("WHEN $id IN (%s) THEN %d" % (",".join(str(i) for i in sorted(ids)), c) for c, ids in sorted(groups.items())) + " END"
            clone.setRenderer(QgsCategorizedSymbolRenderer(expression, [
                QgsRendererCategory(c, recipes.build_symbol(key, "polygon", colors[c % len(colors)], k), clone.name()) for c in sorted(groups)]))
            return True
    color = chosen or (st["fills"][0] if wada else own)
    recipes.apply_recipe(clone, key, color, k, keep_classes=recipes.has_classes(clone))
    return False


def legend_sample(clone, key, k):
    """Una línea sencilla del mismo color: los degradados a lo largo de la línea no se dibujan en la leyenda."""
    r = clone.renderer()
    if key not in ("rio", "cometa") or r.type() != "singleSymbol":
        return None
    from qgis.core import QgsLineSymbol
    own = r.symbol().symbolLayer(0).colorRamp() if hasattr(r.symbol().symbolLayer(0), "colorRamp") else None
    color = own.color(1.0).name() if own is not None else recipes.CATALOG[key][2]
    return QgsLineSymbol.createSimple({"color": color, "width": "%g" % (.9 * k), "capstyle": "round"})


def _ink(color, key):
    """Los rellenos de los estilos son claros: el hilo y la tinta necesitan más cuerpo."""
    from qgis.PyQt.QtGui import QColor
    if key not in ("cruz", "madera", "rayado", "banda", "acuarela"):
        return color
    c = QColor(color)
    hue, sat, light, _a = c.getHsl()
    c.setHsl(max(hue, 0), 0 if hue < 0 else min(255, max(sat, 95)), min(light, 118))
    return c.name()
