"""Conversión de símbolos CIM de ArcGIS Pro (JSON) a símbolos de QGIS.

Cubre lo que más se usa en los estilos de ArcGIS Pro:

* Rellenos: sólido, achurado (``CIMHatchFill``), degradado, imagen, agua.
* Contornos y líneas: grosor, extremos, uniones, guiones (``CIMGeometricEffectDashes``)
  y desplazamiento (``CIMGeometricEffectOffset``).
* Marcadores: vectoriales (se convierten a **SVG incrustado**, con su forma exacta),
  de imagen y de fuente; con colocación dentro del polígono, en el centro, a lo largo
  de la línea o en los extremos.
* Colores RGB, CMYK, HSV, HSL y gris, con transparencia.

Las unidades de ArcGIS son puntos tipográficos: se usan puntos también en QGIS.
Todo lo que no se puede reproducir igual se anota en ``notes`` (no se ignora en silencio).
Las capas de símbolo CIM se listan de arriba hacia abajo; en QGIS es al revés.
"""

import base64
import hashlib
import math
import os
import re

from qgis.PyQt.QtCore import QPointF, Qt
from qgis.PyQt.QtGui import QColor
from qgis.core import (
    Qgis,
    QgsCentroidFillSymbolLayer,
    QgsFillSymbol,
    QgsFillSymbolLayer,
    QgsGeometryGeneratorSymbolLayer,
    QgsFontMarkerSymbolLayer,
    QgsGradientFillSymbolLayer,
    QgsLinePatternFillSymbolLayer,
    QgsLineSymbol,
    QgsMarkerLineSymbolLayer,
    QgsMarkerSymbol,
    QgsPointPatternFillSymbolLayer,
    QgsRasterFillSymbolLayer,
    QgsRasterLineSymbolLayer,
    QgsRasterMarkerSymbolLayer,
    QgsSimpleFillSymbolLayer,
    QgsSimpleLineSymbolLayer,
    QgsSvgMarkerSymbolLayer,
)

from . import halo, line_effects, north_arrows
from ..i18n import tr

POINT = "point"
LINE = "line"
POLYGON = "polygon"
MODEL_NOTE = tr("modelo 3D: en el mapa se dibuja su miniatura")

SYMBOL_TYPES = {"CIMPointSymbol": POINT, "CIMLineSymbol": LINE, "CIMPolygonSymbol": POLYGON}


class CimError(ValueError):
    """El símbolo no se puede convertir."""


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def points_unit():
    from qgis.core import Qgis, QgsUnitTypes

    enum = getattr(Qgis, "RenderUnit", None)
    if enum is not None and hasattr(enum, "Points"):
        return enum.Points
    return QgsUnitTypes.RenderPoints


def cim_color(color, notes=None):
    """``CIMRGBColor`` y compañía → ``QColor`` (la transparencia de CIM va de 0 a 100)."""
    if not color:
        return None
    kind = color.get("type", "CIMRGBColor")
    values = [float(v) for v in color.get("values", [])]

    def alpha(index):
        return values[index] / 100.0 if len(values) > index else 1.0

    if kind == "CIMRGBColor" and len(values) >= 3:
        result = QColor(int(values[0]), int(values[1]), int(values[2]))
        result.setAlphaF(max(0.0, min(1.0, alpha(3))))
        return result
    if kind == "CIMCMYKColor" and len(values) >= 4:
        return QColor.fromCmykF(*[max(0.0, min(1.0, v / 100.0)) for v in values[:4]], max(0.0, min(1.0, alpha(4))))
    if kind == "CIMHSVColor" and len(values) >= 3:
        return QColor.fromHsvF(values[0] / 360.0 % 1.0, values[1] / 100.0, values[2] / 100.0, max(0.0, min(1.0, alpha(3))))
    if kind == "CIMHSLColor" and len(values) >= 3:
        return QColor.fromHslF(values[0] / 360.0 % 1.0, values[1] / 100.0, values[2] / 100.0, max(0.0, min(1.0, alpha(3))))
    if kind == "CIMGrayColor" and values:
        result = QColor(int(values[0]), int(values[0]), int(values[0]))
        result.setAlphaF(max(0.0, min(1.0, alpha(1))))
        return result
    if kind == "CIMLABColor" and len(values) >= 3:
        red, green, blue = lab_to_rgb(values[0], values[1], values[2])
        result = QColor(red, green, blue)
        result.setAlphaF(max(0.0, min(1.0, alpha(3))))
        return result
    if kind == "CIMSpotColor" and (color.get("colorSpace") or {}).get("alternativeColor"):  # tinta especial: su color de pantalla
        result = cim_color(color["colorSpace"]["alternativeColor"], notes)
        result.setAlphaF(max(0.0, min(1.0, result.alphaF() * alpha(1))))
        return result
    if notes is not None:
        notes.append(tr("color {kind} aproximado a gris").format(kind=kind))
    return QColor(128, 128, 128)


def lab_to_rgb(lightness, a, b):
    """CIE L*a*b* (iluminante D65) → sRGB de 8 bits."""
    fy = (lightness + 16) / 116.0
    fx = fy + a / 500.0
    fz = fy - b / 200.0

    def inverse(t):
        return t ** 3 if t ** 3 > 0.008856 else (t - 16 / 116.0) / 7.787

    x, y, z = 0.95047 * inverse(fx), 1.0 * inverse(fy), 1.08883 * inverse(fz)
    linear = (
        3.2406 * x - 1.5372 * y - 0.4986 * z,
        -0.9689 * x + 1.8758 * y + 0.0415 * z,
        0.0557 * x - 0.2040 * y + 1.0570 * z,
    )

    def gamma(c):
        c = 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
        return max(0, min(255, round(c * 255)))

    return tuple(gamma(c) for c in linear)


def _cap(style):
    return {"Butt": Qt.PenCapStyle.FlatCap, "Round": Qt.PenCapStyle.RoundCap, "Square": Qt.PenCapStyle.SquareCap}.get(
        style, Qt.PenCapStyle.RoundCap
    )


def _join(style):
    return {"Bevel": Qt.PenJoinStyle.BevelJoin, "Round": Qt.PenJoinStyle.RoundJoin, "Miter": Qt.PenJoinStyle.MiterJoin}.get(
        style, Qt.PenJoinStyle.RoundJoin
    )


def _effects(layer_json):
    return [effect for effect in layer_json.get("effects") or [] if effect]


# ---------------------------------------------------------------------------
# Capas de símbolo
# ---------------------------------------------------------------------------

HATCH_EFFECT = "CIMGeometricEffectOffsetHatch"


def _dash_endings(layer, effect, template):
    """Con qué parte del patrón empieza la línea (``lineDashEnding``)."""
    ending = str(effect.get("lineDashEnding") or "NoConstraint").split(".")[-1]
    start = {"HalfPattern": template[0] / 2, "HalfGap": -template[-1] / 2, "FullGap": -template[-1]}.get(ending, 0.0)
    if ending in ("NoConstraint", "Custom"):
        start = float(effect.get("offsetAlongLine") or 0)
    if start:
        layer.setDashPatternOffset(start % sum(template) if sum(template) else 0)
    if ending == "FullPattern":
        layer.setAlignDashPattern(True)
    if str(effect.get("controlPointEnding") or "NoConstraint").split(".")[-1] != "NoConstraint":
        layer.setTweakDashPatternOnCorners(True)


def _offset_hatch(layer_json, effect, offset, notes):
    """Rayitas que salen de la línea hacia su derecha (en un polígono, hacia adentro)."""
    from qgis.core import QgsHashedLineSymbolLayer

    length = float(effect.get("length", 5) or 0)
    layer = QgsHashedLineSymbolLayer(True, float(effect.get("spacing", 5) or 5))
    dash = QgsLineSymbol()
    dash.changeSymbolLayer(0, _stroke(layer_json, notes))
    layer.setSubSymbol(dash)
    layer.setHashLength(length)
    layer.setHashLengthUnit(points_unit())  # setOutputUnit no la cambia
    layer.setHashAngle(90 - float(effect.get("angle", 90)))
    layer.setOffset(length / 2 - offset)
    return layer


def _stroke(layer_json, notes):
    color = cim_color(layer_json.get("color"), notes) or QColor("black")
    layer = QgsSimpleLineSymbolLayer(color, float(layer_json.get("width", 1)))
    layer.setPenCapStyle(_cap(layer_json.get("capStyle")))
    layer.setPenJoinStyle(_join(layer_json.get("joinStyle")))
    if float(layer_json.get("width", 1) or 0) <= 0:
        layer.setPenStyle(Qt.PenStyle.NoPen)  # en ArcGIS, grosor 0 = sin trazo; en QGIS sería la línea más fina posible
    offset = 0.0
    for effect in _effects(layer_json):
        kind = effect.get("type")
        if kind == "CIMGeometricEffectDashes":
            template = [float(v) for v in effect.get("dashTemplate") or []]
            if len(template) % 2:
                template = template * 2
            if template:
                layer.setUseCustomDashPattern(True)
                layer.setCustomDashVector(template)
                _dash_endings(layer, effect, template)
        elif kind == "CIMGeometricEffectOffset":
            offset += float(effect.get("offset", 0) or 0)
    if offset:
        layer.setOffset(-offset)  # positivo: a la izquierda en ArcGIS, a la derecha en QGIS
    hatch = [e for e in _effects(layer_json) if e.get("type") == HATCH_EFFECT]
    if hatch:
        rest = [e for e in _effects(layer_json) if e.get("type") not in (HATCH_EFFECT, "CIMGeometricEffectOffset")]
        return _offset_hatch(dict(layer_json, effects=rest), hatch[0], offset, notes)
    expression, skipped = line_effects.build_expression(_effects(layer_json))
    for kind in skipped:
        notes.append(tr("efecto {kind} omitido").format(kind=kind))
    if expression:
        if line_effects.makes_polygon(_effects(layer_json)):
            # Un trazo cuyo efecto deja un polígono dibuja su contorno (el relleno es de las capas de relleno).
            return _generator(f"{IMPORT_MARK} {_stack(layer_json)}{expression}", "Fill", _outline_only(layer))
        line = QgsLineSymbol()
        line.changeSymbolLayer(0, layer)
        return _generator(f"{IMPORT_MARK} {_stack(layer_json)}{expression}", "Line", line)
    return layer


def _stack(layer_json):
    """Los efectos, para poder cambiarlos en la pestaña Estructura."""
    from .layer_edit import stack_comment

    return stack_comment([e for e in _effects(layer_json) if e.get("type") not in line_effects.NATIVE]) + " "


def _generator(expression, symbol_type, sub_symbol, keep_units=False):
    """Generador de geometría en puntos de papel (igual en cualquier escala y resolución), con su sub-símbolo."""
    from qgis.core import QgsGeometryGeneratorSymbolLayer

    generator = QgsGeometryGeneratorSymbolLayer.create({"geometryModifier": expression, "SymbolType": symbol_type})
    generator.setUnits(points_unit())
    if not keep_units:
        sub_symbol.setOutputUnit(points_unit())
    generator.setSubSymbol(sub_symbol)
    return generator


def _imported_fill(fill_layer, expression, layer_json):
    symbol = QgsFillSymbol()
    symbol.changeSymbolLayer(0, fill_layer)
    return _generator(f"{IMPORT_MARK} {_stack(layer_json)}{expression}", "Fill", symbol)


def _outline_only(line_layer):
    symbol = QgsFillSymbol()
    symbol.changeSymbolLayer(0, line_layer)  # un relleno con solo una capa de línea dibuja el contorno
    return symbol


EFFECT_MARK = "/*simbologia_avanzada"
#: Generadores que son parte de un símbolo importado: aplicar o quitar efectos en el panel no los toca.
IMPORT_MARK = "/*sa_cim*/"


#: El generador guarda la capa original completa: al quitar el efecto se devuelve tal cual.
_WHOLE_MARKS = (EFFECT_MARK + " fill */", EFFECT_MARK + " layer */")


def _with_geometry(line_layer, expression, polygon=False):
    """Envuelve la línea en un generador de geometría que aplica los efectos."""
    from qgis.core import QgsGeometryGeneratorSymbolLayer

    generator = QgsGeometryGeneratorSymbolLayer.create({"geometryModifier": f"{EFFECT_MARK} width={line_layer.width()} */ {expression}", "SymbolType": "Fill" if polygon else "Line"})
    generator.setUnits(points_unit())
    if polygon:
        sub = QgsFillSymbol.createSimple({"color": line_layer.color().name(), "outline_style": "no"})
    else:
        sub = QgsLineSymbol()
        sub.changeSymbolLayer(0, line_layer)
    generator.setSubSymbol(sub)
    return generator


def _gradient_stroke(layer_json, notes):
    """Trazo con degradado (``CIMGradientStroke``) → ráfaga de línea de QGIS (degradado a lo ancho)."""
    from qgis.core import QgsLineburstSymbolLayer

    start, end = _ramp_colors(layer_json.get("colorRamp"), notes)
    layer = QgsLineburstSymbolLayer(start, end)
    _use_full_ramp(layer, layer_json.get("colorRamp"))
    layer.setWidth(float(layer_json.get("width", 4)))
    if layer_json.get("gradientMethod", "AcrossLine") != "AcrossLine":
        notes.append(tr("degradado a lo largo de la línea aproximado a degradado a lo ancho"))
    if layer_json.get("gradientType") == "Discrete":
        notes.append(tr("degradado discreto del trazo aproximado a continuo"))
    return layer


def _solid_fill(layer_json, notes):
    layer = QgsSimpleFillSymbolLayer(cim_color(layer_json.get("color"), notes) or QColor("gray"))
    layer.setStrokeStyle(Qt.PenStyle.NoPen)
    return layer


def hatch_normal(rotation):
    """Hacia dónde mueve QGIS las líneas de relleno con un desplazamiento positivo: ``(x, y)`` unitario, la normal de las líneas.

    Medido dibujando con el recorte exacto que pone :func:`_hatch_fill`; en el modo de mosaico el signo cambia según el ángulo.
    """
    angle = math.radians(float(rotation) % 360)
    return -math.sin(angle), math.cos(angle)


def _hatch_fill(layer_json, notes):
    layer = QgsLinePatternFillSymbolLayer()
    layer.setLineAngle(float(layer_json.get("rotation", 0)))
    layer.setDistance(float(layer_json.get("separation", 5)))
    line = layer_json.get("lineSymbol")
    if line:
        layer.setSubSymbol(convert_symbol(line, notes))
    # Por omisión QGIS dibuja un mosaico de píxeles enteros y la separación sale hasta 12 % menor; así es exacta.
    layer.setClipMode(Qgis.LineClipMode.ClipToIntersection)
    # Como ArcGIS, las líneas se cuentan desde la vista y no desde cada polígono: siguen de uno a otro y entre capas de símbolo.
    layer.setCoordinateReference(Qgis.SymbolCoordinateReference.Viewport)
    shift_x, shift_y = float(layer_json.get("offsetX") or 0), float(layer_json.get("offsetY") or 0)
    if shift_x or shift_y:
        # Las líneas de relleno de QGIS solo se desplazan en perpendicular: se proyecta (x, y) sobre la normal.
        x, y = hatch_normal(layer_json.get("rotation", 0))
        layer.setOffset(shift_x * x + shift_y * y)
    return layer


def _ramp_colors(ramp, notes):
    """Colores de los extremos de una rampa CIM (blanco → negro si no se puede leer)."""
    from .cim_ramps import color_stops

    stops = color_stops(ramp, notes)
    if not stops:
        return QColor("white"), QColor("black")
    return stops[0][1], stops[-1][1]


def _use_full_ramp(layer, ramp_json):
    """Pone la rampa completa en una capa de degradado de QGIS cuando tiene más de dos colores."""
    from .cim_ramps import color_stops, gradient_from_stops

    stops = color_stops(ramp_json, [])
    if not stops or len(stops) < 3:
        return
    layer.setColorRamp(gradient_from_stops(stops))
    getattr(layer, "setGradientColorType", getattr(layer, "setColorType", None))(Qgis.GradientColorSource.ColorRamp)


def _buffered_gradient(layer_json, start, end):
    """Degradado desde el borde hacia adentro."""
    from qgis.core import QgsShapeburstFillSymbolLayer

    layer = QgsShapeburstFillSymbolLayer(start, end)
    _use_full_ramp(layer, layer_json.get("colorRamp"))
    size = float(layer_json.get("gradientSize") or 0)
    if layer_json.get("gradientSizeUnits") == "Absolute" and size:
        layer.setUseWholeShape(False)
        layer.setMaxDistance(size)
    return layer


def _gradient_fill(layer_json, notes):
    start, end = _ramp_colors(layer_json.get("colorRamp"), notes)
    layer = QgsGradientFillSymbolLayer(start, end)
    _use_full_ramp(layer, layer_json.get("colorRamp"))
    method = layer_json.get("gradientMethod", "Linear")
    if method == "Buffered":
        return _buffered_gradient(layer_json, start, end)
    size, absolute = layer_json.get("gradientSize"), layer_json.get("gradientSizeUnits") == "Absolute"
    if size and (absolute or float(size) != 100):
        notes.append(tr("tamaño del degradado ({size:g} {v}) sin aplicar: QGIS lo reparte en todo el polígono").format(size=float(size), v='pt' if absolute else '%'))

    gradient_enum = getattr(Qgis, "GradientType", None)
    names = {"Linear": "Linear", "Circular": "Radial", "Rectangular": "Radial"}
    name = names.get(method, "Linear")
    if gradient_enum is not None and hasattr(gradient_enum, name):
        layer.setGradientType(getattr(gradient_enum, name))
    else:
        layer.setGradientType(getattr(QgsGradientFillSymbolLayer, name))
    if method in ("Circular", "Rectangular"):  # medido en ArcGIS Pro 3.4: del borde (esquinas) al centro, sin importar el ángulo
        if method == "Rectangular":
            notes.append(tr("degradado rectangular aproximado a radial"))
        layer.setReferencePoint1(QPointF(0.5, 0.5))
        layer.setReferencePoint2(QPointF(1, 1))
        layer.setColor(end)
        layer.setColor2(start)
        ramp = layer.colorRamp()
        if ramp is not None and layer.gradientColorType() == Qgis.GradientColorSource.ColorRamp:
            ramp = ramp.clone()
            ramp.invert()
            layer.setColorRamp(ramp)
        return layer
    # Medido: el primer color queda hacia donde apunta el ángulo (0 = derecha, 90 = arriba). En QGIS, 0 = arriba.
    layer.setAngle((float(layer_json.get("angle") or 0) - 90) % 360)
    return layer


def _data_url(url):
    """``data:image/png;base64,XXXX`` → ``base64:XXXX`` (imagen incrustada en el símbolo)."""
    if url and url.startswith("data:") and "base64," in url:
        return "base64:" + url.split("base64,", 1)[1]
    return None


def image_cache_dir():
    """Carpeta donde se guardan las imágenes descargadas o teñidas (en el perfil de QGIS del usuario)."""
    from qgis.core import QgsApplication

    folder = os.path.join(QgsApplication.qgisSettingsDirPath(), "simbologia_avanzada", "imagenes")
    os.makedirs(folder, exist_ok=True)
    return folder


def download_image(url):
    """Descarga ``url`` con la red de QGIS (respeta el proxy configurado). Devuelve la ruta local o lanza ``OSError``."""
    from qgis.PyQt.QtCore import QUrl
    from qgis.PyQt.QtNetwork import QNetworkRequest
    from qgis.core import QgsBlockingNetworkRequest

    extension = os.path.splitext(url.split("?", 1)[0])[1].lower()
    extension = extension if extension in (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg", ".webp") else ".png"
    target = os.path.join(image_cache_dir(), hashlib.sha1(url.encode("utf-8")).hexdigest() + extension)  # nosec B324
    if os.path.exists(target):
        return target
    request = QgsBlockingNetworkRequest()
    result = request.get(QNetworkRequest(QUrl(url)))
    no_error = getattr(getattr(QgsBlockingNetworkRequest, "ErrorCode", QgsBlockingNetworkRequest), "NoError")
    if result != no_error:
        raise OSError(request.errorMessage() or tr("error de red"))
    content = request.reply().content()
    if not content:
        raise OSError(tr("la respuesta llegó vacía"))
    with open(target, "wb") as handle:
        handle.write(bytes(content))
    return target


def _load_image(path):
    from qgis.PyQt.QtGui import QImage

    if path.startswith("base64:"):
        return QImage.fromData(base64.b64decode(path[len("base64:"):]))
    return QImage(path)


def _recolored(path, tint, substitutions, notes):
    """Copia de la imagen con los colores sustituidos (``colorSubstitutions``) y teñida (``tintColor``).

    Tinte: cada píxel se multiplica por el color (blanco = colores originales, como dice la especificación).
    """
    from qgis.PyQt.QtGui import QImage

    color = cim_color(tint, notes) if tint else None
    if color is not None and color.name() == "#ffffff":
        color = None
    pairs = {}
    for item in substitutions or []:
        old, new = cim_color(item.get("oldColor"), notes), cim_color(item.get("newColor"), notes)
        if old is not None and new is not None:
            pairs[(old.red(), old.green(), old.blue())] = new
    if color is None and not pairs:
        return path
    image = _load_image(path)
    if image.isNull() or path.lower().endswith(".svg"):
        notes.append(tr("cambio de color de la imagen omitido (no se pudo leer la imagen)"))
        return path
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    for y in range(image.height()):
        for x in range(image.width()):
            pixel = QColor.fromRgba(image.pixel(x, y))
            alpha = pixel.alpha()
            new = pairs.get((pixel.red(), pixel.green(), pixel.blue()))
            if new is not None:
                pixel, alpha = QColor(new), alpha * new.alpha() // 255
            if color is not None:
                pixel = QColor(pixel.red() * color.red() // 255, pixel.green() * color.green() // 255,
                               pixel.blue() * color.blue() // 255)
            pixel.setAlpha(alpha)
            image.setPixel(x, y, pixel.rgba())
    recipe = [path, color.name() if color is not None else ""] + [f"{old}>{new.name()}{new.alpha()}" for old, new in sorted(
        pairs.items(), key=lambda pair: pair[0])]
    key = hashlib.sha1("|".join(recipe).encode("utf-8")).hexdigest()  # nosec B324
    target = os.path.join(image_cache_dir(), key + ".png")
    if not image.save(target, "PNG"):
        notes.append(tr("cambio de color de la imagen omitido (no se pudo guardar la copia)"))
        return path
    if color is not None:
        notes.append(tr("tinte de imagen aproximado (multiplicación de color)"))
    return target


def _first_frame(path):
    """Un cuadro representativo de un GIF incrustado, como PNG incrustado."""
    from qgis.PyQt.QtCore import QBuffer, QByteArray, QIODevice
    from qgis.PyQt.QtGui import QImage, QImageReader

    source = QBuffer()
    source.setData(QByteArray(base64.b64decode(path.split(":", 1)[1])))
    source.open(QIODevice.OpenModeFlag.ReadOnly)
    reader, image, best = QImageReader(source, QByteArray(b"gif")), None, 0
    for _ in range(40):  # hay animaciones que empiezan vacías: se toma el primer cuadro con bastante dibujo
        frame = reader.read()
        if frame.isNull():
            break
        small = frame.convertToFormat(QImage.Format.Format_ARGB32).scaled(16, 16)
        filled = sum(1 for x in range(16) for y in range(16) if small.pixelColor(x, y).alpha() > 40)
        if filled > best * 1.5:
            image, best = frame, filled
    if image is None:
        return None
    target = QBuffer()
    target.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(target, "PNG")
    return "base64:" + base64.b64encode(bytes(target.data())).decode("ascii")


def image_source(layer_json, notes, what=None):
    """Ruta de la imagen de un símbolo CIM para QGIS: incrustada (``base64:``), archivo local o URL descargada.

    Devuelve ``None`` (con aviso en ``notes``) si no se puede obtener. Aplica ``tintColor`` y ``colorSubstitutions``.
    """
    what = what or tr("imagen")
    url = (layer_json.get("url") or "").strip()
    path = _data_url(url)
    if path is None and url:
        from qgis.PyQt.QtCore import QUrl

        local = QUrl(url).toLocalFile() if url.lower().startswith("file:") else url
        if os.path.isfile(local):
            path = local
        elif url.lower().startswith(("http://", "https://")):
            try:
                path = download_image(url)
            except OSError as error:
                notes.append(tr("{what}: no se pudo descargar {url} ({error})").format(what=what, url=url, error=error))
                return None
    if path is None:
        notes.append(tr("{what}: no se encontró el archivo {v}").format(what=what, v=url or tr('(sin ruta)')))
        return None
    if url.startswith("data:image/gif"):
        path = _first_frame(path) or path  # QGIS no dibuja un GIF incrustado
        notes.append(tr("imagen animada: queda fija en un cuadro"))
    return _recolored(path, layer_json.get("tintColor"), layer_json.get("colorSubstitutions"), notes)


def _picture_fill(layer_json, notes):
    path = image_source(layer_json, notes, tr("relleno de imagen"))
    if path is None:
        notes.append(tr("relleno de imagen reemplazado por gris"))
        return QgsSimpleFillSymbolLayer(QColor(200, 200, 200))
    layer = QgsRasterFillSymbolLayer(path)
    height = float(layer_json.get("height") or 0)
    if height:
        image = _load_image(path)  # QGIS pide el ancho del mosaico y ArcGIS da el alto
        layer.setWidth(height * image.width() / image.height() if not image.isNull() and image.height() else height)
    scale_x = float(layer_json.get("scaleX") or 1)
    if abs(scale_x - 1) > 1e-6:
        notes.append(tr("escala X del relleno de imagen omitida"))
    if layer_json.get("rotation"):
        layer.setAngle(-float(layer_json["rotation"]))
    if layer_json.get("offsetX") or layer_json.get("offsetY"):
        layer.setOffset(QPointF(float(layer_json.get("offsetX") or 0), -float(layer_json.get("offsetY") or 0)))
    return layer


def _turn(x, y, degrees):
    """Gira ``(x, y)`` en sentido antihorario. QGIS gira el desplazamiento junto con el marcador y ArcGIS no: se compensa."""
    if not degrees or not (x or y):
        return x, y
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return x * c - y * s, x * s + y * c


def _place(layer, layer_json, width, height):
    """Giro, desplazamiento y punto de anclaje de un marcador (el punto del marcador que cae sobre la entidad)."""
    if layer_json.get("rotation"):
        layer.setAngle(-float(layer_json["rotation"]))  # CIM: antihorario; QGIS: horario
    x, y = _turn(float(layer_json.get("offsetX") or 0), float(layer_json.get("offsetY") or 0), -float(layer_json.get("rotation") or 0))
    anchor = layer_json.get("anchorPoint") or {}
    anchor_x, anchor_y = float(anchor.get("x") or 0), float(anchor.get("y") or 0)
    if layer_json.get("anchorPointUnits") != "Absolute":  # relativo: fracción del tamaño, desde el centro
        anchor_x, anchor_y = anchor_x * width, anchor_y * height
    x, y = x - anchor_x, y - anchor_y
    if abs(x) > 1e-4 or abs(y) > 1e-4:
        layer.setOffset(QPointF(x, -y))
    return layer


def _picture_marker(layer_json, notes):
    path = image_source(layer_json, notes, tr("marcador de imagen"))
    if path is None:
        notes.append(tr("marcador de imagen reemplazado por círculo"))
        return None
    size = float(layer_json.get("size", 6))
    image = _load_image(path)  # ArcGIS da el alto del marcador y QGIS pide el ancho
    layer = QgsRasterMarkerSymbolLayer(path, size * image.width() / image.height() if not image.isNull() and image.height() else size)
    return _place(layer, layer_json, layer.size(), size)


def _model_thumbnail(layer_json, notes):
    """Modelo 3D en un mapa 2D: la miniatura que el propio símbolo trae."""
    if not layer_json.get("thumbnail"):
        notes.append(tr("capa 3D CIMglTFMarker3D sin miniatura: omitida"))
        return None
    notes.append(MODEL_NOTE)
    return _picture_marker(dict(layer_json, url=layer_json["thumbnail"], tintColor=None), notes)


def _cim_font(family, style):
    from qgis.PyQt.QtGui import QFont

    font = QFont(family)
    font.setBold("bold" in str(style or "").lower())
    font.setItalic("italic" in str(style or "").lower())
    return font


def _glyph_shift(family, style, character, size):
    """Lo que hay que mover el carácter: ArcGIS centra su dibujo; QGIS, su ancho de avance y media altura de la fuente."""
    from qgis.PyQt.QtGui import QFontMetricsF, QPainterPath

    font = _cim_font(family, style)
    font.setPixelSize(200)
    path = QPainterPath()
    path.addText(0, 0, font, character)
    if path.isEmpty():
        return 0.0, 0.0
    metrics, box = QFontMetricsF(font), path.boundingRect()
    scale = size / 200.0
    x = -(box.center().x() - metrics.horizontalAdvance(character) / 2) * scale
    y = -(box.center().y() + metrics.ascent() / 2) * scale
    return round(x, 3), round(y, 3)


def _character_marker(layer_json, notes):
    font = layer_json.get("fontFamilyName", "Arial")
    character = chr(int(layer_json.get("characterIndex", 33)))
    layer = QgsFontMarkerSymbolLayer(font, character, float(layer_json.get("size", 10)))
    inner = layer_json.get("symbol")
    color = _first_fill_color(inner, notes) if inner else None
    if color is not None:
        layer.setColor(color)
    from ..compat import font_families

    families = font_families()
    if families and font not in families:
        notes.append(tr("la fuente «{font}» no está instalada: el carácter puede verse distinto").format(font=font))
    _place(layer, layer_json, layer.size(), layer.size())
    dx, dy = _glyph_shift(font, layer_json.get("fontStyleName"), character, layer.size())
    layer.setOffset(QPointF(layer.offset().x() + dx, layer.offset().y() + dy))
    return layer


def _first_fill_color(symbol_json, notes):
    for layer in (symbol_json or {}).get("symbolLayers") or []:
        if layer.get("type") in ("CIMSolidFill", "CIMSolidStroke") and layer.get("enable", True):
            return cim_color(layer.get("color"), notes)
    return None


# -- Marcadores vectoriales → SVG --------------------------------------------------

def _svg_color(color):
    if color is None:
        return "none", 0.0
    return color.name(), color.alphaF()


def _arc_through(start, through, end):
    """Arco circular de ``start`` a ``end`` que pasa por ``through`` (``{"c": [fin, punto intermedio]}``)."""
    (x1, y1), (x2, y2), (x3, y3) = start, through, end
    line = [f"L{x3:.4f} {y3:.4f}"]
    if math.hypot(x3 - x1, y3 - y1) < 1e-9:  # círculo completo: el punto intermedio es el opuesto
        radius = math.hypot(x2 - x1, y2 - y1) / 2
        if radius < 1e-9:
            return line
        return [f"A{radius:.4f} {radius:.4f} 0 1 0 {x2:.4f} {y2:.4f}", f"A{radius:.4f} {radius:.4f} 0 1 0 {x3:.4f} {y3:.4f}"]
    cross = (x2 - x1) * (y3 - y1) - (y2 - y1) * (x3 - x1)
    a, b, c = math.hypot(x2 - x3, y2 - y3), math.hypot(x1 - x3, y1 - y3), math.hypot(x1 - x2, y1 - y2)
    if abs(cross) < 1e-9 * max(b * b, 1e-9):
        return line
    radius = a * b * c / (2 * abs(cross))
    large = 1 if a * a + c * c > b * b else 0  # ángulo agudo en el punto intermedio = arco mayor
    return [f"A{radius:.4f} {radius:.4f} 0 {large} {1 if cross > 0 else 0} {x3:.4f} {y3:.4f}"]


def _text_path(graphic, notes):
    """``(d, color, (xmin, ymin, xmax, ymax))`` de un texto dentro de un marcador, con las letras convertidas en contornos."""
    from qgis.PyQt.QtGui import QPainterPath

    symbol, point = graphic.get("symbol") or {}, graphic.get("geometry") or {}
    text = str(graphic.get("textString") or "")
    font = _cim_font(symbol.get("fontFamilyName") or "Arial", symbol.get("fontStyleName"))
    font.setPixelSize(200)
    path = QPainterPath()
    path.addText(0, 0, font, text)
    from ..compat import font_families

    if (symbol.get("fontFamilyName") or "Arial") not in font_families():
        notes.append(tr("la fuente «{v}» no está instalada: el texto puede verse distinto").format(v=symbol.get('fontFamilyName') or 'Arial'))
    if path.isEmpty():
        return "", None, None
    box, scale = path.boundingRect(), float(symbol.get("height") or 10) / 200.0
    across = {"Left": box.left(), "Right": box.right()}.get(symbol.get("horizontalAlignment"), box.center().x())
    down = {"Top": box.top(), "Bottom": box.bottom(), "Baseline": 0.0}.get(symbol.get("verticalAlignment"), box.center().y())
    x0, y0 = float(point.get("x") or 0), float(point.get("y") or 0)
    turn = math.radians(float(symbol.get("angle") or 0))
    cos, sin = math.cos(turn), math.sin(turn)

    def place(x, y):  # del dibujo de la letra al marco, girado alrededor del punto
        x, y = (x - across) * scale, -(y - down) * scale
        return x0 + x * cos - y * sin, y0 + x * sin + y * cos

    commands, index = [], 0
    while index < path.elementCount():
        element = path.elementAt(index)
        kind = int(getattr(element.type, "value", element.type))
        points = [path.elementAt(index + i) for i in range(3 if kind == 2 else 1)]
        where = " ".join("{:.4f} {:.4f}".format(*place(p.x, p.y)) for p in points)
        commands.append("MLC"[kind] + where)
        index += len(points)
    corners = [place(x, y) for x in (box.left(), box.right()) for y in (box.top(), box.bottom())]
    extent = (min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners))
    return " ".join(commands), _first_fill_color(symbol.get("symbol"), notes) or QColor("black"), extent


def _svg_path_from_geometry(geometry, notes):
    """Rings/paths/curveRings de una geometría CIM → atributo ``d`` de SVG (coordenadas del marco)."""
    parts = []
    for key, closed in (("rings", True), ("paths", False), ("curveRings", True), ("curvePaths", False)):
        for ring in geometry.get(key) or []:
            commands = []
            current = None
            for element in ring:
                if isinstance(element, list):
                    point = (float(element[0]), float(element[1]))
                    commands.append(("M" if current is None else "L") + f"{point[0]:.4f} {point[1]:.4f}")
                    current = point
                elif isinstance(element, dict) and "a" in element and current is not None:
                    end, center = element["a"][0], element["a"][1]
                    radius = math.hypot(current[0] - center[0], current[1] - center[1])
                    end = (float(end[0]), float(end[1]))
                    if math.isclose(end[0], current[0], abs_tol=1e-9) and math.isclose(end[1], current[1], abs_tol=1e-9):
                        # Círculo completo: dos medios arcos.
                        opposite = (2 * center[0] - current[0], 2 * center[1] - current[1])
                        commands.append(f"A{radius:.4f} {radius:.4f} 0 1 0 {opposite[0]:.4f} {opposite[1]:.4f}")
                        commands.append(f"A{radius:.4f} {radius:.4f} 0 1 0 {end[0]:.4f} {end[1]:.4f}")
                    else:
                        minor = int(element["a"][2]) if len(element["a"]) > 2 else 0
                        clockwise = int(element["a"][3]) if len(element["a"]) > 3 else 0
                        radii, turn = (radius, radius), 0.0
                        if len(element["a"]) > 6:  # arco de elipse: giro (radianes), semieje mayor y proporción entre ejes
                            turn, major = math.degrees(float(element["a"][4])), float(element["a"][5])
                            radii = (major, major * float(element["a"][6]))
                        commands.append(f"A{radii[0]:.4f} {radii[1]:.4f} {turn:.3f} {1 - minor} {1 - clockwise} {end[0]:.4f} {end[1]:.4f}")
                    current = end
                elif isinstance(element, dict) and "b" in element and current is not None:
                    end, c1, c2 = element["b"][0], element["b"][1], element["b"][2]
                    commands.append(f"C{c1[0]:.4f} {c1[1]:.4f} {c2[0]:.4f} {c2[1]:.4f} {end[0]:.4f} {end[1]:.4f}")
                    current = (float(end[0]), float(end[1]))
                elif isinstance(element, dict) and "c" in element and current is not None:
                    end, through = [(float(p[0]), float(p[1])) for p in element["c"][:2]]
                    commands += _arc_through(current, through, end)
                    current = end
            if commands:
                parts.append(" ".join(commands) + (" Z" if closed else ""))
    if "x" in geometry and "y" in geometry and not parts:
        notes.append(tr("gráfico de punto dentro de un marcador omitido"))
    return " ".join(parts)


def vector_marker_svg(marker_json, notes):
    """SVG equivalente a un ``CIMVectorMarker``. Devuelve ``(svg_bytes, ancho/alto)``."""
    frame = marker_json.get("frame") or {"xmin": -5, "ymin": -5, "xmax": 5, "ymax": 5}
    xmin, ymin, xmax, ymax = (float(frame[k]) for k in ("xmin", "ymin", "xmax", "ymax"))
    width, height = max(xmax - xmin, 1e-6), max(ymax - ymin, 1e-6)
    size = float(marker_json.get("size", 10)) or 10.0
    # El SVG usa unidades del marco. Si el símbolo se escala en proporción, los grosores ya vienen en ellas; si no, en puntos.
    points_to_frame = 1.0 if marker_json.get("scaleSymbolsProportionally") else height / size
    elements = []
    clipped = bool(marker_json.get("clippingPath"))
    overflow = 0.0
    for graphic in marker_json.get("markerGraphics") or []:
        geometry = graphic.get("geometry") or {}
        if (graphic.get("symbol") or {}).get("type") == "CIMTextSymbol":
            d, color, box = _text_path(graphic, notes)
            if d:
                if not clipped:
                    overflow = max(overflow, xmin - box[0], ymin - box[1], box[2] - xmax, box[3] - ymax)
                name, alpha = _svg_color(color)
                elements.append(f'<path d="{d}" fill="{name}" fill-opacity="{alpha:.3f}" stroke="none"/>')
            continue
        d = _svg_path_from_geometry(geometry, notes)
        if not d:
            continue
        symbol = graphic.get("symbol") or {}
        fill, fill_alpha, stroke, stroke_alpha, stroke_width = None, 0.0, None, 0.0, 0.0
        ends = ("round", "round")
        for layer in reversed(symbol.get("symbolLayers") or []):
            if not layer.get("enable", True):
                continue
            if layer.get("type") == "CIMSolidFill":
                fill, fill_alpha = _svg_color(cim_color(layer.get("color"), notes))
            elif layer.get("type") == "CIMSolidStroke":
                stroke, stroke_alpha = _svg_color(cim_color(layer.get("color"), notes))
                stroke_width = float(layer.get("width", 1)) * points_to_frame
                if stroke_width <= 0:
                    stroke = None
                ends = (str(layer.get("joinStyle") or "Round").lower(), str(layer.get("capStyle") or "Round").lower())
            else:
                notes.append(tr("capa {get} dentro de un marcador simplificada").format(get=layer.get('type')))
        closed = bool(geometry.get("rings") or geometry.get("curveRings"))
        attributes = [f'd="{d}"', 'fill-rule="evenodd"']
        if closed and fill:
            attributes += [f'fill="{fill}"', f'fill-opacity="{fill_alpha:.3f}"']
        else:
            attributes.append('fill="none"')
        if stroke:
            if not clipped and stroke_alpha:
                overflow = max(overflow, _overflow(geometry, (xmin, ymin, xmax, ymax), stroke_width / 2))
            attributes += [
                f'stroke="{stroke}"',
                f'stroke-opacity="{stroke_alpha:.3f}"',
                f'stroke-width="{stroke_width:.4f}"',
                f'stroke-linejoin="{ends[0]}"',
                f'stroke-linecap="{ends[1]}"',
            ]
        elements.append("<path " + " ".join(attributes) + "/>")
    if not elements:
        raise CimError(tr("el marcador vectorial no tiene gráficos que se puedan dibujar"))
    if overflow > 0:  # el trazo que sale del marco se dibuja completo: el lienzo crece lo mismo por cada lado
        xmin, ymin, xmax, ymax = xmin - overflow, ymin - overflow, xmax + overflow, ymax + overflow
        width, height = xmax - xmin, ymax - ymin
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{xmin:.4f} {-ymax:.4f} {width:.4f} {height:.4f}" '
        f'width="{width:.4f}" height="{height:.4f}">'
        f'<g transform="scale(1,-1)">{"".join(elements)}</g></svg>'
    )
    return svg.encode("utf-8"), width / height


def _overflow(geometry, frame, half_width):
    """Cuánto sale del marco un trazo de ``half_width`` a cada lado (en unidades del marco)."""
    points = []
    for key in ("rings", "paths", "curveRings", "curvePaths"):
        for ring in geometry.get(key) or []:
            for element in ring:
                points.append(element if isinstance(element, list) else next(iter(element.values()))[0])
                if isinstance(element, dict) and "a" in element and len(points) > 1:  # el arco puede salir más que sus puntas
                    center, radius = element["a"][1], math.dist(points[-1][:2], element["a"][1][:2])
                    if math.dist(points[-1][:2], points[-2][:2]) < 1e-9:
                        points += [(center[0] - radius, center[1] - radius), (center[0] + radius, center[1] + radius)]
    xmin, ymin, xmax, ymax = frame
    out = [max(xmin - p[0], p[0] - xmax, ymin - p[1], p[1] - ymax) for p in points]
    return max(0.0, min(max(out, default=0.0), 0.0) + half_width)


def _vector_marker(layer_json, notes):
    svg, aspect = vector_marker_svg(layer_json, notes)
    size = float(layer_json.get("size", 10))
    frame = layer_json.get("frame") or {"xmin": -5, "ymin": -5, "xmax": 5, "ymax": 5}
    frame_width, frame_height = max(frame["xmax"] - frame["xmin"], 1e-6), max(frame["ymax"] - frame["ymin"], 1e-6)
    drawn = size * float(re.search(rb'viewBox="\S+ \S+ \S+ (\S+)"', svg).group(1)) / frame_height  # con lo que sale del marco
    layer = QgsSvgMarkerSymbolLayer("base64:" + base64.b64encode(svg).decode("ascii"), drawn * aspect)
    if abs(aspect - 1) > 1e-4:
        layer.setFixedAspectRatio(1.0 / aspect)
    return _place(layer, layer_json, size * frame_width / frame_height, size)


def _marker_layer(layer_json, notes):
    kind = layer_json.get("type")
    if kind == "CIMVectorMarker":
        return _vector_marker(layer_json, notes)
    if kind == "CIMCharacterMarker":
        return _character_marker(layer_json, notes)
    if kind == "CIMPictureMarker":
        return _picture_marker(layer_json, notes)
    if kind == "CIMglTFMarker3D":
        return _model_thumbnail(layer_json, notes)
    return None


def _placed_marker(layer_json, context, notes):
    """Un marcador con su colocación (dentro de polígonos, a lo largo de líneas…)."""
    marker_layer = _marker_layer(layer_json, notes)
    if marker_layer is None:
        return None
    if context == POINT:
        return marker_layer  # en un símbolo de punto, el marcador va directo
    # En polígonos y líneas, el marcador va dentro de un sub-símbolo (que pasa a ser su dueño).
    marker = QgsMarkerSymbol()
    marker.changeSymbolLayer(0, marker_layer)
    marker.setOutputUnit(points_unit())
    placement = layer_json.get("markerPlacement") or {}
    from . import cim_placement

    if context == POLYGON and placement.get("type") not in cim_placement.LINE_PLACEMENTS:
        return cim_placement.in_polygon(marker, placement, notes)
    # En polígonos, estas colocaciones siguen el contorno: QGIS admite marcadores en línea en un relleno.
    layers = cim_placement.along_line(marker, placement, notes, polygon=context == POLYGON)
    offset = sum(float(e.get("offset") or 0) for e in _effects(layer_json) if e.get("type") == "CIMGeometricEffectOffset")
    for layer in layers if offset else []:
        if isinstance(layer, QgsMarkerLineSymbolLayer):
            layer.setOffset(layer.offset() - offset)
    expression, skipped = line_effects.build_expression(_effects(layer_json))
    notes.extend(tr("efecto {kind} omitido").format(kind=kind) for kind in skipped)
    if not expression or not layers or any(not isinstance(layer, QgsMarkerLineSymbolLayer) for layer in layers):
        return layers
    line = QgsLineSymbol()
    line.deleteSymbolLayer(0)
    for layer in layers:
        line.appendSymbolLayer(layer)
    if line_effects.makes_polygon(_effects(layer_json)):
        expression = f"boundary({expression})"
    return [_generator(f"{IMPORT_MARK} {expression}", "Line", line)]


def _point_geometry(layer_json, kind, notes):
    """Trazo o relleno en un símbolo de punto: solo existe si un efecto (radial, sector, polígono) crea la forma."""
    effects = _effects(layer_json)
    if not effects or effects[0].get("type") not in line_effects.FROM_POINT:
        if kind == "CIMSolidStroke":
            notes.append(tr("trazo sin efecto que lo dibuje en un símbolo de punto: omitido"))
        return None
    expression, skipped = line_effects.build_expression(effects)
    notes.extend(tr("efecto {kind} omitido").format(kind=k) for k in skipped)
    expression = f"{IMPORT_MARK} {expression}"
    polygon = line_effects.makes_polygon(effects)
    if kind == "CIMSolidFill":
        if not polygon:
            return None
        fill = QgsFillSymbol()
        fill.changeSymbolLayer(0, _solid_fill(layer_json, notes))
        return _generator(expression, "Fill", fill)
    native = [e for e in effects if e.get("type") in line_effects.NATIVE]
    line = _stroke(dict(layer_json, effects=native), notes)
    if polygon:
        return _generator(expression, "Fill", _outline_only(line))
    symbol = QgsLineSymbol()
    symbol.changeSymbolLayer(0, line)
    return _generator(expression, "Line", symbol)


def _polygon_effects(layer_json):
    """Efectos de un relleno. El desplazamiento, que en una línea es nativo, aquí agranda (+) o encoge (-) el polígono."""
    effects = [{"type": "CIMGeometricEffectBuffer", "size": e["offset"]} if e.get("type") == "CIMGeometricEffectOffset" and e.get("offset")
               else e for e in _effects(layer_json)]
    return [e for e in effects if e.get("type") not in line_effects.NATIVE]


def _convert_layer(layer_json, context, notes):
    if not layer_json.get("enable", True):
        return None
    kind = layer_json.get("type")
    if context == POINT and kind in ("CIMSolidStroke", "CIMSolidFill"):
        return _point_geometry(layer_json, kind, notes)
    if kind == "CIMSolidStroke":
        return _stroke(layer_json, notes)
    if context == LINE and kind in ("CIMSolidFill", "CIMHatchFill", "CIMGradientFill", "CIMPictureFill") \
            and line_effects.makes_polygon(_effects(layer_json)):
        # Relleno en un símbolo de línea: el efecto (cónico, buffer, envolvente…) crea el polígono que se rellena.
        expression, skipped = line_effects.build_expression(_effects(layer_json))
        notes.extend(tr("efecto {kind} omitido").format(kind=k) for k in skipped)
        inner = _convert_layer(dict(layer_json, effects=[]), POLYGON, notes)
        return _imported_fill(inner, expression, layer_json) if inner is not None else None
    if kind in ("CIMSolidFill", "CIMHatchFill", "CIMGradientFill", "CIMPictureFill") and context == POLYGON             and _polygon_effects(layer_json):
        plain = dict(layer_json, effects=[])
        expression, skipped = line_effects.build_expression(_polygon_effects(layer_json))
        notes.extend(tr("efecto {kind} omitido").format(kind=k) for k in skipped)
        inner = _convert_layer(plain, context, notes)
        return _imported_fill(inner, expression, {"effects": _polygon_effects(layer_json)}) if inner is not None and expression else inner
    if kind == "CIMSolidFill":
        if context == POLYGON:
            return _solid_fill(layer_json, notes)
        if context == LINE:
            return _stroke({"color": layer_json.get("color"), "width": 1}, notes)
        return None
    if kind == "CIMHatchFill":
        return _hatch_fill(layer_json, notes)
    if kind == "CIMGradientFill":
        return _gradient_fill(layer_json, notes)
    if kind == "CIMPictureFill":
        return _picture_fill(layer_json, notes)
    if kind in ("CIMWaterFill",):
        notes.append(tr("relleno de agua animado convertido a relleno sólido"))
        color = layer_json.get("color") or {"type": "CIMRGBColor", "values": [86, 160, 211, 100]}
        return _solid_fill({"color": color}, notes)
    if kind in ("CIMVectorMarker", "CIMCharacterMarker", "CIMPictureMarker", "CIMglTFMarker3D"):
        return _placed_marker(layer_json, context, notes)
    if kind == "CIMGradientStroke":
        return _gradient_stroke(layer_json, notes)
    if kind == "CIMPictureStroke":
        path = image_source(layer_json, notes, tr("trazo de imagen"))
        if path is not None:
            line = QgsRasterLineSymbolLayer(path)
            line.setWidth(float(layer_json.get("width", 4)))
            return line
        notes.append(tr("trazo de imagen convertido a línea sólida"))
        return _stroke({"color": layer_json.get("color"), "width": layer_json.get("width", 1)}, notes)
    if kind in ("CIMMaterialSymbolLayer", "CIMObjectMarker3D", "CIMProceduralSymbolLayer"):
        notes.append(tr("capa 3D {kind} omitida").format(kind=kind))
        return None
    notes.append(tr("capa {kind} no soportada").format(kind=kind))
    return None


# ---------------------------------------------------------------------------
# Símbolo completo
# ---------------------------------------------------------------------------

def symbol_kind(cim):
    if cim.get("type") == "CIMSymbolReference":
        cim = cim.get("symbol") or {}
    return SYMBOL_TYPES.get(cim.get("type"))


def convert_symbol(cim, notes=None):
    """CIM (``CIMPointSymbol``, ``CIMLineSymbol``, ``CIMPolygonSymbol`` o referencia) → ``QgsSymbol``."""
    notes = notes if notes is not None else []
    if not isinstance(cim, dict):
        raise CimError(tr("el símbolo no es un objeto CIM"))
    if cim.get("type") == "CIMSymbolReference":
        cim = cim.get("symbol") or {}
    if cim.get("type") in north_arrows.TYPES:  # flecha de norte con declinación: se arma con las piezas que trae
        cim = north_arrows.symbol(cim)
    context = SYMBOL_TYPES.get(cim.get("type"))
    if context is None:
        raise CimError(tr("tipo de símbolo {get} no soportado").format(get=cim.get('type')))
    symbol = {POINT: QgsMarkerSymbol, LINE: QgsLineSymbol, POLYGON: QgsFillSymbol}[context]()
    converted = []
    layer_notes = []
    shared = [effect for effect in cim.get("effects") or [] if effect]  # efectos de todo el símbolo: van antes que los de cada capa
    for layer_json in reversed(cim.get("symbolLayers") or []):
        if shared:
            layer_json = dict(layer_json, effects=shared + _effects(layer_json))
        try:
            layer = _convert_layer(layer_json, context, layer_notes)
        except CimError as error:
            layer_notes.append(str(error))
            layer = None
        if layer is not None:
            converted += layer if isinstance(layer, list) else [layer]
    notes.extend(layer_notes)
    if not converted:
        reason = "; ".join(sorted(set(layer_notes)))
        raise CimError(tr("ninguna capa del símbolo se pudo convertir") + (f" ({reason})" if reason else ""))
    for layer in converted:
        symbol.appendSymbolLayer(layer)
    symbol.deleteSymbolLayer(0)  # la capa por defecto que crea QGIS
    symbol.setOutputUnit(points_unit())
    for layer in converted:
        if getattr(layer, "sa_map_interval", False):  # setOutputUnit también cambia la unidad del intervalo
            layer.setIntervalUnit(layer.sa_map_interval)
    if context == POINT and cim.get("angle"):
        symbol.setAngle(-float(cim["angle"]))
    if context == POINT and cim.get("haloSymbol") and cim.get("haloSize"):
        if halo.available():
            halo.write(symbol, convert_symbol(cim["haloSymbol"], notes), float(cim["haloSize"]), points_unit())
        else:
            notes.append(tr("halo del símbolo de punto omitido: {lower}{v}").format(lower=halo.NEEDS[0].lower(), v=halo.NEEDS[1:]))
    return symbol


def _with_fill_geometry(fill_layer, expression):
    """Envuelve una capa de relleno en un generador de geometría de polígonos."""
    from qgis.core import QgsGeometryGeneratorSymbolLayer

    generator = QgsGeometryGeneratorSymbolLayer.create({"geometryModifier": f"{EFFECT_MARK} fill */ {expression}", "SymbolType": "Fill"})
    generator.setUnits(points_unit())
    sub = QgsFillSymbol()
    sub.changeSymbolLayer(0, fill_layer)
    generator.setSubSymbol(sub)
    return generator


def _with_line_layer(line_layer, expression, polygon):
    """Envuelve una capa de línea de cualquier tipo (marcadores, tramas, degradado…) sin perder sus opciones."""
    if polygon:  # como al importar: el trazo dibuja el contorno del polígono que deja el efecto
        kind, sub = "Fill", _outline_only(line_layer)
    else:
        kind, sub = "Line", QgsLineSymbol()
        sub.changeSymbolLayer(0, line_layer)
    return _generator(f"{_WHOLE_MARKS[1]} {expression}", kind, sub, keep_units=True)


def _apply_to_layer(symbol, index, effects):
    """Aplica ``effects`` solo a la capa ``index`` del símbolo. Devuelve los omitidos."""
    from qgis.core import QgsLineSymbolLayer

    layer = symbol.symbolLayer(index)
    expression, skipped = line_effects.build_expression(effects)
    if not expression:
        return skipped
    if isinstance(layer, QgsGeometryGeneratorSymbolLayer):
        return skipped + [tr("la capa ya tiene un generador de geometría")]
    polygon = line_effects.makes_polygon(effects)
    if isinstance(layer, QgsLineSymbolLayer):
        if isinstance(symbol, QgsFillSymbol) and not polygon:
            # El contorno de un polígono es una línea: así también sirven Recorte, Extensión o Zigzag.
            expression = expression.replace("$geometry", "boundary($geometry)")
        symbol.changeSymbolLayer(index, _with_line_layer(layer.clone(), expression, polygon))
    elif isinstance(layer, QgsFillSymbolLayer):
        symbol.changeSymbolLayer(index, _with_fill_geometry(layer.clone(), expression))
    return skipped


def apply_line_effects(symbol, effects):
    """Aplica efectos CIM a las capas de línea o de relleno de un símbolo (lo modifica).

    Un efecto con la clave ``symbolLayer`` (posición de la capa; 0 = la de abajo) solo se aplica a esa capa,
    como los efectos de cada capa de símbolo en ArcGIS Pro; los demás, a todas. En cada capa se respeta el
    orden de la lista. Quita antes los efectos puestos por este módulo. Devuelve los efectos no soportados.
    """
    clear_line_effects(symbol)
    targets = {effect["symbolLayer"] for effect in effects if effect.get("symbolLayer") is not None}
    if targets:
        skipped = []
        for index in range(symbol.symbolLayerCount()):
            own = [e for e in effects if e.get("symbolLayer") in (None, index)]
            if index in targets:
                skipped += _apply_to_layer(symbol, index, own)
            elif own:
                skipped += _apply_to_all(symbol, own, [index])
        return list(dict.fromkeys(skipped))
    return _apply_to_all(symbol, effects, range(symbol.symbolLayerCount()))


def _apply_to_all(symbol, effects, indexes):
    expression, skipped = line_effects.build_expression(effects)
    if not expression:
        return skipped
    polygon = line_effects.makes_polygon(effects)
    for index in indexes:
        layer = symbol.symbolLayer(index)
        if isinstance(symbol, QgsFillSymbol):
            if isinstance(layer, QgsFillSymbolLayer) and not isinstance(layer, QgsGeometryGeneratorSymbolLayer):
                symbol.changeSymbolLayer(index, _with_fill_geometry(layer.clone(), expression))
        elif isinstance(layer, QgsSimpleLineSymbolLayer):
            symbol.changeSymbolLayer(index, _with_geometry(layer.clone(), expression, polygon))
    return skipped


def is_plugin_effect(layer):
    """``True`` si el generador de geometría lo creó este módulo (y no el usuario)."""
    from qgis.core import QgsGeometryGeneratorSymbolLayer

    return isinstance(layer, QgsGeometryGeneratorSymbolLayer) and layer.geometryExpression().startswith(EFFECT_MARK)


def clear_line_effects(symbol):
    """Devuelve a línea simple las capas envueltas por ``apply_line_effects``; no toca otros generadores."""
    for index in range(symbol.symbolLayerCount()):
        layer = symbol.symbolLayer(index)
        if not is_plugin_effect(layer) or layer.subSymbol() is None:
            continue
        inner = layer.subSymbol()
        if layer.geometryExpression().startswith(_WHOLE_MARKS) and inner.symbolLayerCount():
            symbol.changeSymbolLayer(index, inner.symbolLayer(0).clone())
        elif inner.symbolLayerCount() and isinstance(inner.symbolLayer(0), QgsSimpleLineSymbolLayer):
            symbol.changeSymbolLayer(index, inner.symbolLayer(0).clone())
        elif inner.symbolLayerCount():
            match = re.search(r"width=([0-9.eE+-]+)", layer.geometryExpression())
            width = float(match.group(1)) if match else 0.5
            symbol.changeSymbolLayer(index, QgsSimpleLineSymbolLayer(inner.color(), width))
