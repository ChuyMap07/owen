"""Simbología temática de puntos y líneas: mapa de calor y símbolos proporcionales."""

from qgis.core import QgsHeatmapRenderer, QgsProperty, QgsSingleSymbolRenderer, QgsSymbol

from .registry import RISK_EDIT, Param, ToolError


def register(qtools):
    reg = qtools.registry

    def _kind(lyr):
        from .data_tools import _geom_kind
        return _geom_kind(lyr)

    def remember(lyr):
        prev = lyr.renderer().clone() if lyr.renderer() else None
        qtools._push_undo("estilo de '%s'" % lyr.name(),
                          lambda: (lyr.setRenderer(prev.clone()) if prev else None, qtools._refresh(lyr)))

    @reg.tool("set_heatmap_style",
              "Muestra una capa de PUNTOS como mapa de calor (densidad): zonas con más puntos se ven más intensas. "
              "Es sólo simbología (no crea capas). Opcionalmente pondera por un campo numérico.",
              [Param("layer", "string", "capa de puntos"),
               Param("radius_mm", "number", "radio de influencia en mm", required=False, default=10),
               Param("weight_field", "string", "campo numérico de peso (p. ej. población)", required=False),
               Param("ramp", "string", "rampa de color (Reds, Viridis, Magma, Spectral…)", required=False,
                     default="Reds")],
              risk=RISK_EDIT, aliases={"radius": "radius_mm", "field": "weight_field", "weight": "weight_field"})
    def set_heatmap_style(layer, radius_mm=10, weight_field=None, ramp="Reds"):
        from .style_tools import _ramp
        lyr = qtools.resolve_layer(layer, vector=True)
        if _kind(lyr) != "point":
            raise ToolError("El mapa de calor necesita una capa de puntos y '%s' no lo es. Para polígonos usa "
                            "set_graduated_style." % lyr.name())
        color_ramp, ramp_name = _ramp(ramp or "Reds")
        renderer = QgsHeatmapRenderer()
        renderer.setRadius(max(1.0, min(float(radius_mm or 10), 100.0)))
        renderer.setColorRamp(color_ramp)
        if weight_field:
            field = qtools._field(lyr, weight_field)
            if not lyr.fields().field(field).isNumeric():
                raise ToolError("El campo de peso '%s' no es numérico." % field)
            renderer.setWeightExpression('"%s"' % field)
        remember(lyr)
        lyr.setRenderer(renderer)
        qtools._refresh(lyr)
        return {"message": "'%s' como mapa de calor (radio %g mm, rampa %s%s)." % (
            lyr.name(), renderer.radius(), ramp_name, ", peso %s" % weight_field if weight_field else "")}

    @reg.tool("set_proportional_symbols",
              "Símbolos proporcionales: el tamaño de cada punto (o el grosor de cada línea) depende de un campo "
              "numérico, p. ej. ciudades más grandes según su población.",
              [Param("layer", "string", "capa de puntos o líneas"),
               Param("field", "string", "campo numérico"),
               Param("min_size", "number", "tamaño mínimo en mm (por defecto 1.5; líneas 0.3)", required=False),
               Param("max_size", "number", "tamaño máximo en mm (por defecto 10; líneas 3)", required=False),
               Param("color", "string", "color del símbolo", required=False)],
              risk=RISK_EDIT)
    def set_proportional_symbols(layer, field, min_size=None, max_size=None, color=None):
        lyr = qtools.resolve_layer(layer, vector=True)
        kind = _kind(lyr)
        if kind not in ("point", "line"):
            raise ToolError("Los símbolos proporcionales son para puntos o líneas; '%s' es de polígonos. Usa "
                            "set_graduated_style (coropleta)." % lyr.name())
        field = qtools._field(lyr, field)
        if not lyr.fields().field(field).isNumeric():
            raise ToolError("El campo '%s' no es numérico." % field)
        idx = lyr.fields().indexOf(field)
        low, high = lyr.minimumValue(idx), lyr.maximumValue(idx)
        if low is None or high is None or float(high) <= float(low):
            raise ToolError("El campo '%s' no tiene un rango de valores útil." % field)
        smin = float(min_size or (1.5 if kind == "point" else 0.3))
        smax = float(max_size or (10 if kind == "point" else 3))
        if smax <= smin:
            raise ToolError("max_size debe ser mayor que min_size.")
        expr = 'coalesce(scale_linear("%s", %r, %r, %g, %g), %g)' % (field, float(low), float(high), smin, smax, smin)
        renderer = lyr.renderer()
        symbol = renderer.symbol().clone() if isinstance(renderer, QgsSingleSymbolRenderer) \
            else QgsSymbol.defaultSymbol(lyr.geometryType())
        if color:
            from .style_tools import _color
            symbol.setColor(_color(color))
        prop = QgsProperty.fromExpression(expr)
        if kind == "point":
            symbol.setDataDefinedSize(prop)
        else:
            symbol.setDataDefinedWidth(prop)
        remember(lyr)
        lyr.setRenderer(QgsSingleSymbolRenderer(symbol))
        qtools._refresh(lyr)
        return {"message": "Símbolos proporcionales en '%s' según %s (%g a %g mm; valores de %s a %s)." % (
            lyr.name(), field, smin, smax, "{:,.2f}".format(float(low)), "{:,.2f}".format(float(high)))}

    return reg
