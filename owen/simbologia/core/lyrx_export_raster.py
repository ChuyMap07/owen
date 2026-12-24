"""Simbología ráster de QGIS → colorizador del CIM (``CIMRaster…Colorizer``). Es el inverso de :mod:`lyrx_raster`.

Las bandas del CIM empiezan en 0 y las de QGIS en 1.
"""

import math

from qgis.core import QgsColorRampShader

from . import classification as cls
from . import raster as rr
from .cim_export import color_to_cim, ramp_to_cim
from .cim_ramps import gradient_from_stops, ramp_from_colors
from .ramps import ramp_from_config
from ..i18n import tr

STRETCH_TYPES = {
    rr.MIN_MAX: "MinimumMaximum", rr.STD_DEV: "StandardDeviations", rr.PERCENT_CLIP: "PercentMinimumMaximum", rr.EQUALIZE: "HistogramEqualize",
    rr.NONE: "None", rr.SQUARE_ROOT: "SquareRoot", rr.LOGARITHM: "Logarithm", rr.ESRI: "ESRI", rr.SPECIFICATION: "HistogramSpecification",
}
HISTOGRAM_BINS = 256
NATIVE = {
    "raster_stretch": ("singlebandpseudocolor",), "raster_classify": ("singlebandpseudocolor",), "raster_discrete": ("singlebandpseudocolor",),
    "raster_unique": ("paletted",), "raster_colormap": ("paletted",), "raster_rgb": ("multibandcolor",), "raster_hillshade": ("hillshade",),
}


def _number(value):
    value = float(value)
    return str(int(value)) if value.is_integer() else repr(value)


def _shader(renderer):
    shader = renderer.shader()
    function = shader.rasterShaderFunction() if shader is not None else None
    if not isinstance(function, QgsColorRampShader):
        raise ValueError(tr("El ráster no tiene una rampa de color que se pueda exportar."))
    return function


def _ranges_match(first, second):
    size = max(abs(first[1] - first[0]), 1e-12)
    return all(abs(a - b) <= size * 1e-6 for a, b in zip(first, second))


def _histogram(quantiles):
    """Cuantiles (0 a 1) → conteos de un histograma de intervalos iguales con la misma forma."""
    step = 1.0 / (len(quantiles) - 1)

    def below(position):
        total = 0.0
        for start, end in zip(quantiles, quantiles[1:]):
            if position >= end:
                total += step
            elif position > start:
                total += step * (position - start) / (end - start)
        return total

    edges = [below(i / HISTOGRAM_BINS) for i in range(HISTOGRAM_BINS)] + [1.0]
    return [round((b - a) * 1e6, 3) for a, b in zip(edges, edges[1:])]


def _stretch_type(config, deviations):
    method = config.get("stretch", rr.MIN_MAX)
    result = {"stretchType": STRETCH_TYPES[method]}
    if method == rr.STD_DEV:
        result[deviations] = float(config.get("std_factor", 2.0))
    elif method == rr.PERCENT_CLIP:
        result.update(minPercent=float(config.get("clip_low", 0.5)), maxPercent=float(config.get("clip_high", 0.5)))
    return method, result


def _stats_type(config):
    return "AreaOfView" if config.get("statistics") == rr.VIEW else "Dataset"


def _data_range(layer, band, method, config):
    """Rango que daría ArcGIS con los datos completos; si el panel usa otro, se guarda como personalizado."""
    values = rr.sample_values(layer, band)
    if method == rr.NONE:
        return rr.unstretched_range(layer, band, values)
    return rr.stretch_range(values, method, config.get("std_factor", 2.0), config.get("clip_low", 0.5), config.get("clip_high", 0.5))


def _stretch(renderer, layer, config, notes):
    if renderer.type() == "singlebandgray":
        white = getattr(renderer.gradient(), "name", "") == "WhiteToBlack" or renderer.gradient() == 1
        ramp = ramp_from_colors(["#ffffff", "#000000"] if white else ["#000000", "#ffffff"])
        enhancement = renderer.contrastEnhancement()
        band, config = renderer.grayBand() if hasattr(renderer, "grayBand") else renderer.inputBand(), {}
        if enhancement is not None:
            low, high = enhancement.minimumValue(), enhancement.maximumValue()
        else:
            low, high = rr.stretch_range(rr.sample_values(layer, band), rr.MIN_MAX)
    else:
        band, function = renderer.band(), _shader(renderer)
        ramp = ramp_from_config(config.get("ramp"))
        low, high = function.minimumValue(), function.maximumValue()
        if ramp is None:  # hecho en QGIS: la rampa sale de sus paradas
            items = function.colorRampItemList()
            low, high = items[0].value, items[-1].value
            if high <= low:
                raise ValueError(tr("La rampa del ráster no tiene un rango de valores que se pueda exportar."))
            ramp = gradient_from_stops([((item.value - low) / (high - low), item.color) for item in items])
    cim_ramp = ramp_to_cim(ramp)
    if cim_ramp is None:
        raise ValueError(tr("El esquema de color del ráster no se puede exportar."))
    method, result = _stretch_type(config, "standardDeviationParam")
    result = {"type": "CIMRasterStretchColorizer", "bandIndex": band - 1, "colorRamp": cim_ramp, "statsType": _stats_type(config), **result,
              "invert": bool(config.get("invert"))}
    gamma = float(config.get("gamma") or 1.0)
    result.update(useGammaStretch=abs(gamma - 1) > 1e-9, gammaValue=gamma)
    if config.get("statistics") != rr.VIEW and method != rr.NONE and not _ranges_match((low, high), _data_range(layer, band, method, config)):
        result.update(useCustomStretchMinMax=True, customStretchMin=low, customStretchMax=high)
    if method == rr.SQUARE_ROOT and low >= 0:
        # ArcGIS Pro compara estos límites con la raíz del valor; sin ellos satura todo lo que pasa de 1.
        result.update(useCustomStretchMinMax=True, customStretchMin=round(math.sqrt(low), 9), customStretchMax=round(math.sqrt(high), 9))
    if method == rr.LOGARITHM:
        notes.append(tr("estirado Logarítmico: ArcGIS Pro 3.4 lo abre, pero al dibujarlo satura los valores; vuelve a elegirlo en su panel"))
    if method == rr.ESRI and rr.unstretched_range(layer, band, [0.0, 1.0]) != (0.0, 255.0):
        notes.append(tr("estirado Esri: ArcGIS Pro solo lo aplica bien a rásteres de 8 bits; en los demás dibuja un solo color"))
    if method == rr.SPECIFICATION:
        reference = (config.get("specification") or {}).get("reference")
        if reference:
            result["specificationHistogram"] = {"type": "StatsHistogram", "min": 0, "max": HISTOGRAM_BINS - 1, "histogram": _histogram(reference)}
        else:
            result["stretchType"] = "MinimumMaximum"
            notes.append(tr("puntos de la especificación de histograma omitidos: ArcGIS no documenta en qué unidades van; se exporta como mínimo-máximo"))
    if config.get("background"):
        value, color = config["background"]
        result.update(displayBackgroundValue=True, backgroundValue=float(value), backgroundColor=color_to_cim(color))
    return result


def _breaks(renderer):
    function = _shader(renderer)
    items = function.colorRampItemList()
    upper = [item.value if math.isfinite(item.value) else renderer.classificationMax() for item in items]
    return function.minimumValue(), upper, items


def _classify(renderer, layer, config, notes):
    minimum, upper, items = _breaks(renderer)
    names = {value: key for key, value in cls.CIM_METHODS.items()}
    return {
        "type": "CIMRasterClassifyColorizer", "field": "Value", "classificationMethod": names.get(config.get("method", cls.MANUAL), "Manual"),
        "minimumBreak": float(config.get("minimum", minimum)), "showInAscendingOrder": True, "normalizationType": "Nothing",
        "bandIndex": renderer.band() - 1,
        "classBreaks": [{"type": "CIMRasterClassBreak", "upperBound": value, "label": item.label, "color": color_to_cim(item.color)}
                        for value, item in zip(upper, items)],
    }


def _discrete(renderer, layer, config, notes):
    ramp = ramp_to_cim(ramp_from_config(config.get("ramp")))
    if ramp is None:
        raise ValueError(tr("El esquema de color del ráster no se puede exportar."))
    if not config.get("repeat"):
        notes.append(tr("Discreto: ArcGIS repite los colores valor por valor (valor módulo número de colores), no los reparte en intervalos"))
    elif not _ranges_match((config["minimum"], config["maximum"]), _data_range(layer, renderer.band(), rr.MIN_MAX, {})):
        notes.append(tr("rango del ráster Discreto omitido: ArcGIS reparte los colores en todo el rango de los datos"))
    if renderer.band() != 1:
        notes.append(tr("banda {band} del ráster Discreto: el colorizador de ArcGIS no guarda la banda, elígela allá").format(band=renderer.band()))
    return {"type": "CIMRasterDiscreteColorColorizer", "numColors": int(config["colors"]), "colorRamp": ramp}


def _entries(renderer):
    if renderer.type() == "paletted":
        return [(item.value, item.color, item.label) for item in renderer.classes()]
    return [(item.value, item.color, item.label) for item in _shader(renderer).colorRampItemList()]


def _band_of(renderer):
    return renderer.inputBand() if hasattr(renderer, "inputBand") else renderer.band()


def _unique(renderer, layer, config, notes):
    if _band_of(renderer) != 1:
        notes.append(tr("valores únicos de la banda {renderer}: ArcGIS solo los dibuja de la primera; extrae la banda a otro ráster").format(renderer=_band_of(renderer)))
    return {
        "type": "CIMRasterUniqueValueColorizer", "fieldName": "Value", "useDefaultColor": False,
        "groups": [{"type": "CIMRasterUniqueValueGroup", "heading": "Value", "classes": [
            {"type": "CIMRasterUniqueValueClass", "values": [_number(value)], "label": label, "color": color_to_cim(color), "editable": True, "visible": True}
            for value, color, label in _entries(renderer)]}],
    }


def _colormap(renderer, layer, config, notes):
    entries = _entries(renderer)
    if not all(float(value).is_integer() for value, _, _ in entries):
        notes.append(tr("mapa de colores con valores decimales exportado como valores únicos"))
        return _unique(renderer, layer, config, notes)
    values = [int(value) for value, _, _ in entries]
    return {"type": "CIMRasterColorMapColorizer", "bandID": _band_of(renderer) - 1, "values": values, "min": min(values), "max": max(values),
            "colors": [color_to_cim(color) for _, color, _ in entries], "labels": [label for _, _, label in entries]}


def _rgb(renderer, layer, config, notes):
    method, result = _stretch_type(config, "standardDeviationsParam")
    result = {"type": "CIMRasterRGBColorizer", **result, "stretchStatsType": _stats_type(config)}
    custom = {}
    different = False
    channels = (("Red", renderer.redBand(), renderer.redContrastEnhancement()), ("Green", renderer.greenBand(), renderer.greenContrastEnhancement()),
                ("Blue", renderer.blueBand(), renderer.blueContrastEnhancement()))
    for name, band, enhancement in channels:
        used = band > 0
        result[f"use{name}Band"] = used
        if not used:
            continue
        result[f"{name.lower()}BandIndex"] = band - 1
        if enhancement is not None and enhancement.maximumValue() > enhancement.minimumValue():
            limits = (enhancement.minimumValue(), enhancement.maximumValue())
            custom.update({f"customStretchMin{name}": limits[0], f"customStretchMax{name}": limits[1]})
            different = different or not _ranges_match(limits, _data_range(layer, band, method, config))
    if different and config.get("statistics") != rr.VIEW:
        result.update(useCustomStretchMinMax=True, **custom)
    if renderer.alphaBand() > 0:
        result.update(useAlphaBand=True, alphaBandIndex=renderer.alphaBand() - 1)
    saturation = layer.hueSaturationFilter().saturation() if layer.hueSaturationFilter() is not None else 0
    if saturation:
        result["saturation"] = int(saturation)
    if config.get("background"):
        result["displayBackgroundValue"] = True
        result.update({f"backgroundValue{name}": float(value) for name, value in zip(("Red", "Green", "Blue"), config["background"])})
    return result


def _hillshade(renderer, layer, config, notes):
    band = renderer.band() if hasattr(renderer, "band") else renderer.inputBand()
    if band != 1:
        notes.append(tr("relieve de la banda {band}: ArcGIS usa la primera").format(band=band))
    return {"type": "CIMRasterShadedReliefColorizer", "azimuth": renderer.azimuth(), "altitude": renderer.altitude(), "zFactor": renderer.zFactor(),
            "hillShadeType": "Multidirectional" if renderer.multiDirectional() else "Traditional", "scalingType": "None",
            "colorRamp": ramp_to_cim(ramp_from_colors(["#000000", "#ffffff"]))}


_BUILDERS = {
    "raster_stretch": _stretch, "raster_classify": _classify, "raster_discrete": _discrete, "raster_unique": _unique, "raster_colormap": _colormap,
    "raster_rgb": _rgb, "raster_hillshade": _hillshade,
}


def _kind(renderer, config):
    """``(tipo de simbología, ¿la configuración es de este renderizador?)``."""
    native = renderer.type()
    if native in NATIVE.get(config.get("renderer"), ()):
        return config["renderer"], True
    if native == "singlebandpseudocolor":
        types = getattr(QgsColorRampShader, "Type", QgsColorRampShader)
        shader_type = _shader(renderer).colorRampType()
        return {types.Discrete: "raster_classify", types.Exact: "raster_unique"}.get(shader_type, "raster_stretch"), False
    return {"singlebandgray": "raster_stretch", "paletted": "raster_unique", "multibandcolor": "raster_rgb", "hillshade": "raster_hillshade"}.get(native), False


def colorizer(layer, config, notes):
    """Colorizador del CIM de la capa ráster. Lanza ``ValueError`` si no se puede exportar."""
    renderer = layer.renderer()
    if renderer is None:
        raise ValueError(tr("El ráster no tiene simbología."))
    kind, ours = _kind(renderer, config)
    if kind is None:
        raise ValueError(tr("La simbología ráster «{type}» no se puede exportar a .lyrx.").format(type=renderer.type()))
    result = _BUILDERS[kind](renderer, layer, config if ours else {}, notes)
    nodata = renderer.nodataColor()
    if nodata.isValid() and nodata.alpha():
        result["noDataColor"] = color_to_cim(nodata)
    adjust, hue = layer.brightnessFilter(), layer.hueSaturationFilter()
    if adjust is not None and (adjust.brightness() or adjust.contrast() or adjust.gamma() != 1):
        notes.append(tr("brillo, contraste o gamma de la capa ráster omitidos"))
    if hue is not None and (hue.invertColors() or (hue.saturation() and kind != "raster_rgb")):
        notes.append(tr("inversión o saturación de la capa ráster omitida"))
    return result
