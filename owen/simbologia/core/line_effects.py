"""Efectos geométricos de línea de ArcGIS Pro (CIM) como expresiones de geometría de QGIS.

Los efectos se aplican en orden sobre la geometría y se dibujan con un generador de geometría
en puntos de papel, así que no dependen de la escala ni de la resolución.
Los efectos que QGIS ya hace de forma nativa (guiones, desplazamiento) no pasan por aquí.
"""

# Efectos con equivalente nativo en la capa de línea simple.
NATIVE = ("CIMGeometricEffectDashes", "CIMGeometricEffectOffset")


def _pt(value):
    return round(float(value), 4)


def _wave(e, g):
    """Onda. Medido en ArcGIS Pro 3.4: la onda completa mide dos periodos, ajustados para que quepa un número entero
    de ondas (al menos una), y la amplitud es la altura total (de cresta a valle)."""
    period, height = max(_pt(e.get("period", 3)), 0.01), _pt(e.get("amplitude", 2))
    shape = str(e.get("waveform", "")).split(".")[-1]
    if shape == "Random":
        # Aproximación: largo medio de 1.2 periodos y crestas de hasta 0.57 amplitudes, como las medidas en ArcGIS Pro.
        return (f"wave_randomized({g}, {round(period * 0.7, 4)}, {round(period * 1.7, 4)}, "
                f"{round(height * 0.15, 4)}, {round(height * 0.57, 4)}, {int(e.get('seed', 1))})")
    size = f"coalesce(nullif(length({g}), 0), perimeter({g}))"  # en un polígono, su contorno
    count = f"max(1, round({size} / {round(period * 2, 4)}))"
    if shape in ("Square", "Triangle"):
        return _angular_wave(g, count, round(height / 2.0, 4), shape)
    # wave() redondea hacia arriba el número de ondas: se le pide un poco menos de las que tocan.
    return f"wave({g}, {size} / ({count} - 0.001), {round(height / 2.0, 4)})"


def _angular_wave(g, count, peak, shape):
    """Onda triangular o cuadrada: empieza y termina en la línea, con las crestas perpendiculares a ella."""
    half = f"(length({g}) / (2 * {count}))"
    if shape == "Triangle":
        pos, side, last = f"(@element + 0.5) * {half}", "@element", f"2 * {count} - 1"
    else:  # Square: dos vértices por escalón; el segundo, justo antes del siguiente
        pos = f"(floor((@element + 1) / 2) * {half} - (@element % 2) * 0.01)"
        side, last = "floor(@element / 2)", f"4 * {count} - 1"
    point = (f"project(line_interpolate_point({g}, {pos}), if({side} % 2 = 0, {peak}, {-peak}), "
             f"radians(line_interpolate_angle({g}, {pos}) + 90))")
    return (f"make_line(array_cat(array(start_point({g})), array_foreach(generate_series(0, {last}), {point}), "
            f"array(end_point({g}))))")


def _cut(e, g):
    begin, end = _pt(e.get("beginCut", 1)), _pt(e.get("endCut", 1))
    return f"line_substring({g}, {begin}, length({g}) - {end})"


def _extension(e, g):
    return f"extend({g}, 0, {_pt(e.get('length', 5))})"


def _move(e, g):
    return f"translate({g}, {_pt(e.get('offsetX', 1))}, {-_pt(e.get('offsetY', -1))})"


def _rotate(e, g):
    return f"rotate({g}, {-float(e.get('angle', 15))}, centroid({g}))"


def _reverse(e, g):
    # QGIS no invierte polígonos: la función da NULL y no se dibujaba nada.
    return f"coalesce(reverse({g}), {g})" if e.get("reverse", True) else g


def _suppress(e, g):
    return "NULL" if e.get("suppress", True) and not e.get("invert") else g


def _jog(e, g):
    """Quiebre en la posición (%) con ángulo y longitud: el trazo se desplaza de lado y sigue."""
    pos = float(e.get("position", 50)) / 100.0
    length = _pt(e.get("length", 20))
    angle = float(e.get("angle", 225))
    return (
        f"with_variable('t', {g}, with_variable('c', line_interpolate_point(@t, length(@t) * {pos}), "
        f"make_line(start_point(@t), @c, translate(@c, {length} * cos(radians({angle})), "
        f"{-1} * {length} * sin(radians({angle}))), end_point(@t))))"
    )


def _scale(e, g):
    # La especificación escribe la X en mayúscula; en minúscula quedó en estilos guardados con versiones anteriores.
    x, y = (float(e.get(f"{axis}ScaleFactor", e.get(f"{axis.lower()}ScaleFactor", 1.15))) for axis in "XY")
    return f"scale({g}, {x}, {y})"


# Producen polígonos.
POLYGON_EFFECTS = {
    "CIMGeometricEffectBuffer", "CIMGeometricEffectTaperedPolygon", "CIMGeometricEffectEnclosingPolygon",
    "CIMGeometricEffectCircularSector", "CIMGeometricEffectRegularPolygon",
}
# Crean una forma a partir de un punto (en símbolos de punto).
FROM_POINT = {
    "CIMGeometricEffectRadial", "CIMGeometricEffectCircularSector", "CIMGeometricEffectRegularPolygon",
    "CIMGeometricEffectBuffer",
}


def _enum(value, default):
    return str(value or default).split(".")[-1]


def _add_control_points(e, g):
    """Los puntos de control solo guían guiones y marcadores: la forma de la línea no cambia."""
    return g


def _arrow(e, g):
    """Flecha a lo largo de la línea: dos trazos paralelos separados ``width`` y una punta de 1.5 veces ese ancho
    y de largo igual a él (medido en ArcGIS Pro 3.4 con las flechas de su galería)."""
    width = max(_pt(e.get("width", 5)), 0.01)
    half, head, wing = round(width / 2.0, 4), width, round(width * 0.75, 4)
    kind = _enum(e.get("arrowType"), "OpenEnded")
    neck = f"line_interpolate_point(@t, max(length(@t) - {head}, 0))"
    angle = "azimuth(@n, end_point(@t))"
    body = "line_substring(@t, 0, max(length(@t) - %s, 0.01))" % head
    left, right = f"offset_curve(@b, {half})", f"offset_curve(@b, {-half})"
    tip = (f"make_line(project(@n, {half}, {angle} - pi()/2), project(@n, {wing}, {angle} - pi()/2), end_point(@t), "
           f"project(@n, {wing}, {angle} + pi()/2), project(@n, {half}, {angle} + pi()/2))")
    parts = [left, right, tip]
    if kind == "Block":
        back = "azimuth(start_point(@b), line_interpolate_point(@b, min(length(@b), 0.5)))"
        parts.append(f"make_line(project(start_point(@b), {half}, {back} - pi()/2), project(start_point(@b), {half}, {back} + pi()/2))")
    elif kind == "Crossed":
        parts = [f"make_line(start_point({left}), end_point({right}))", f"make_line(start_point({right}), end_point({left}))", tip]
    return (f"with_variable('t', {g}, with_variable('n', {neck}, with_variable('b', {body}, "
            f"collect_geometries({', '.join(parts)}))))")


def _offset_tangent(e, g):
    """Mueve la línea en la dirección de su primer o último tramo."""
    offset = _pt(e.get("offset", 0))
    if _enum(e.get("method"), "BeginningOfLine") == "EndOfLine":
        angle = "azimuth(line_interpolate_point(@t, max(length(@t) - 0.5, 0)), end_point(@t))"
    else:
        angle = "azimuth(start_point(@t), line_interpolate_point(@t, min(length(@t), 0.5)))"
    return (f"with_variable('t', {g}, with_variable('a', {angle}, "
            f"translate(@t, {offset} * sin(@a), {offset} * cos(@a))))")


def _enclosing(e, g):
    method = _enum(e.get("method"), "ClosePath")
    if method == "ConvexHull":
        return f"convex_hull({g})"
    if method == "RectangularBox":
        return f"bounds({g})"
    return f"make_polygon(close_line({g}))"


# Las unidades del generador son puntos con el eje Y hacia abajo: los ángulos antihorarios restan en Y.
def _polar_point(radius, degrees):
    return f"make_point(x(@p) + {radius} * cos(radians({degrees})), y(@p) - {radius} * sin(radians({degrees})))"


def _radial(e, g):
    return f"with_variable('p', {g}, make_line(@p, {_polar_point(_pt(e.get('length', 5)), float(e.get('angle', 0)))}))"


def _sector(e, g):
    radius, start = _pt(e.get("radius", 5)), float(e.get("startAngle", 0))
    sweep = (float(e.get("endAngle", 90)) - start) % 360 or 360.0
    steps = max(4, int(sweep / 6))
    arc = f"array_foreach(generate_series(0, {steps}), {_polar_point(radius, f'{start} + @element * {round(sweep / steps, 6)}')})"
    return f"with_variable('p', {g}, make_polygon(make_line(array_cat(array(@p), {arc}, array(@p)))))"


def _regular_polygon(e, g):
    radius, edges, angle = _pt(e.get("radius", 5)), int(e.get("edges", 4)), float(e.get("angle", 0))
    if edges < 3:  # así lo define la especificación: menos de 3 lados = círculo
        return f"buffer({g}, {radius}, 16)"
    points = f"array_foreach(generate_series(0, {edges}), {_polar_point(radius, f'{angle} + @element * {round(360.0 / edges, 6)}')})"
    return f"with_variable('p', {g}, make_polygon(close_line(make_line({points}))))"


def _buffer(e, g):
    return f"buffer({g}, {_pt(e.get('size', 1))})"


def _taper(e, g):
    start, end = _pt(e.get("fromWidth", 0)), _pt(e.get("toWidth", 1))
    # QGIS redondea las puntas y ArcGIS las corta rectas en los extremos de la línea: se recorta con un buffer de puntas planas.
    return f"intersection(tapered_buffer({g}, {start}, {end}, 8), buffer({g}, max({start}, {end}), 8, 'flat'))"


def _donut(e, g):
    """Anillo interior del ancho dado (el polígono menos su reducción)."""
    return f"difference({g}, buffer({g}, {-_pt(e.get('width', 2))}))"


_BUILDERS = {
    "CIMGeometricEffectAddControlPoints": _add_control_points,
    "CIMGeometricEffectArrow": _arrow,
    "CIMGeometricEffectOffsetTangent": _offset_tangent,
    "CIMGeometricEffectEnclosingPolygon": _enclosing,
    "CIMGeometricEffectRadial": _radial,
    "CIMGeometricEffectCircularSector": _sector,
    "CIMGeometricEffectRegularPolygon": _regular_polygon,
    "CIMGeometricEffectDonut": _donut,
    "CIMGeometricEffectSuppress": _suppress,
    "CIMGeometricEffectJog": _jog,
    "CIMGeometricEffectScale": _scale,
    "CIMGeometricEffectBuffer": _buffer,
    "CIMGeometricEffectTaperedPolygon": _taper,
    "CIMGeometricEffectWave": _wave,
    "CIMGeometricEffectCut": _cut,
    "CIMGeometricEffectExtension": _extension,
    "CIMGeometricEffectMove": _move,
    "CIMGeometricEffectRotate": _rotate,
    "CIMGeometricEffectReverse": _reverse,
}


def build_expression(effects, base="$geometry"):
    """Lista de efectos CIM → ``(expresión, no_soportados)``. La expresión es ``None`` si no hay efectos."""
    expression, skipped = None, []
    for effect in effects:
        kind = effect.get("type")
        if kind in NATIVE:
            continue
        builder = _BUILDERS.get(kind)
        if builder is None:
            skipped.append(kind)
            continue
        expression = builder(effect, expression or base)
    return expression, skipped


def makes_polygon(effects):
    """``True`` si el último efecto aplicado deja un polígono."""
    kinds = [e.get("type") for e in effects if e.get("type") not in NATIVE and e.get("type") in _BUILDERS]
    return bool(kinds) and kinds[-1] in POLYGON_EFFECTS
