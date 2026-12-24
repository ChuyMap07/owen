"""Simbología ráster de un ``.lyrx`` de ArcGIS Pro (``CIMRaster…Colorizer``) → renderizador nativo de QGIS.

Los nombres de propiedades siguen la especificación pública del CIM (github.com/Esri/cim-spec, v3).
Las bandas del CIM empiezan en 0 y las de QGIS en 1.
"""

from qgis.PyQt.QtGui import QColor
from qgis.core import QgsGradientColorRamp

from . import cim_ramps, ramps
from . import classification as cls
from . import raster as rr
from .cim import cim_color
from ..i18n import tr

CURVES = {"SquareRoot": rr.SQUARE_ROOT, "Logarithm": rr.LOGARITHM, "ESRI": rr.ESRI}
NAMES = {
    "CIMRasterCMYKColorizer": tr("Compuesto CMYK"), "CIMRasterFlowColorizer": tr("Flujo"),
}


def raster_definition(document):
    """Primera capa del documento con un colorizador ráster (también dentro de un mosaico o servicio)."""
    for definition in document.get("layerDefinitions") or [document]:
        if definition.get("colorizer"):
            return definition
    raise ValueError(tr("El archivo .lyrx no contiene una capa ráster con simbología."))


def renderer_from_colorizer(data, layer):
    """``(renderizador, configuración del panel, notas)`` de un colorizador del CIM para el ráster ``layer``."""
    kind = data.get("type") or ""
    notes = []
    builder = _BUILDERS.get(kind)
    if kind == "CIMRasterVectorFieldColorizer":
        raise ValueError(tr("El Campo vectorial crea una capa de flechas nueva: usa la opción «Campo vectorial» del panel ({data}).").format(data=_vector_field_hint(data)))
    if builder is None:
        raise ValueError(tr("La simbología ráster {get} no tiene equivalente en QGIS.").format(get=NAMES.get(kind, kind)))
    renderer, config = builder(data, layer, notes)
    color = cim_color(data["noDataColor"]) if data.get("noDataColor") else None
    if color is not None and color.isValid() and color.alpha():
        renderer.setNodataColor(color)
    return renderer, config, notes


def _band(layer, index, notes):
    band = int(index or 0) + 1
    if band > layer.bandCount():
        notes.append(tr("la capa no tiene la banda {band}: se usa la 1").format(band=band))
        return 1
    return band


def _ramp(data, notes):
    ramp = cim_ramps.ramp_from_cim(data.get("colorRamp"), notes)
    return ramp if ramp is not None else QgsGradientColorRamp(QColor("black"), QColor("white"))


def _stretch_settings(data, values, notes, deviations="standardDeviationParam"):
    """``(método, configuración, mínimo, máximo)`` del estiramiento del CIM."""
    kind = str(data.get("stretchType") or "MinimumMaximum")
    settings = {}
    method = rr.MIN_MAX
    if kind == "StandardDeviations":
        method = rr.STD_DEV
        settings["std_factor"] = float(data.get(deviations) or 2)
    elif kind in ("PercentMinimumMaximum", "PercentClip"):
        method = rr.PERCENT_CLIP
        settings["clip_low"] = float(data.get("minPercent") or 0)
        settings["clip_high"] = float(data.get("maxPercent") or 0)
    elif kind == "HistogramEqualize":
        method = rr.EQUALIZE
    elif kind == "None":
        method = rr.NONE
    elif kind in CURVES and deviations == "standardDeviationParam":
        method = CURVES[kind]
        if method == rr.LOGARITHM:
            notes.append(tr("estiramiento Logarítmico: la fórmula exacta de ArcGIS no es pública"))
    elif kind == "HistogramSpecification" and deviations == "standardDeviationParam":
        histogram = (data.get("specificationHistogram") or {}).get("histogram")
        try:
            quantiles = rr.quantiles_from_histogram(histogram)
        except ValueError:
            notes.append(tr("especificación de histograma sin histograma de referencia: se usa mínimo-máximo"))
        else:
            method = rr.SPECIFICATION
            settings["specification"] = {"reference": quantiles, "name": tr("histograma del .lyrx")}
        if (data.get("histogramEditInfo") or {}).get("breakPointsX"):
            notes.append(tr("los puntos de quiebre del histograma se omiten: escríbelos en el panel"))
    elif kind not in ("MinimumMaximum", "Custom"):
        notes.append(tr("estiramiento {kind} aproximado a mínimo-máximo").format(kind=kind))
    low, high = rr.stretch_range(values, method, settings.get("std_factor", 2.0),
                                 settings.get("clip_low", 0.5), settings.get("clip_high", 0.5))
    return method, settings, low, high


def _custom_range(data, notes):
    if not data.get("useCustomStretchMinMax"):
        return None
    low, high = float(data.get("customStretchMin") or 0), float(data.get("customStretchMax") or 0)
    if high > low:
        return low, high
    notes.append(tr("el mínimo y máximo personalizados no son válidos: se calculan de los datos"))
    return None


def _statistics(kind, custom):
    """``RasterStretchStatsType`` → origen de las estadísticas del panel."""
    if custom:
        return rr.CUSTOM
    return {"AreaOfView": rr.VIEW, "GlobalStats": rr.CUSTOM}.get(kind, rr.DATASET)


def _stretch(data, layer, notes):
    band = _band(layer, data.get("bandIndex"), notes)
    values = rr.sample_values(layer, band)
    method, settings, low, high = _stretch_settings(data, values, notes)
    if method == rr.NONE:
        low, high = rr.unstretched_range(layer, band, values)
    custom = _custom_range(data, notes)
    if custom and method == rr.SQUARE_ROOT and custom[0] >= 0:
        custom = (custom[0] ** 2, custom[1] ** 2)  # ArcGIS guarda los límites en unidades de la raíz
        if max(abs(a - b) for a, b in zip(custom, (low, high))) <= max(abs(low), abs(high)) * 1e-6:
            custom = None  # son los de los datos: se escriben siempre porque ArcGIS no los calcula solo
    low, high = custom or (low, high)
    gamma = float(data.get("gammaValue") or 1.0) if data.get("useGammaStretch") else 1.0
    invert = bool(data.get("invert"))
    ramp = _ramp(data, notes)
    background = None
    if data.get("displayBackgroundValue"):
        color = cim_color(data["backgroundColor"]) if data.get("backgroundColor") else None
        background = (float(data.get("backgroundValue") or 0), color if color is not None else QColor(0, 0, 0, 0))
    renderer = rr.build_stretch(layer, band, ramp, low, high, gamma=gamma, invert=invert,
                                equalize_values=values if method == rr.EQUALIZE else None,
                                curve=method if method in rr.CURVES else None, mean=sum(values) / len(values), background=background,
                                mapping=rr.mapping_from_reference(values, settings["specification"]["reference"])
                                if method == rr.SPECIFICATION else None)
    config = {"renderer": "raster_stretch", "stretch": method, "gamma": gamma, "invert": invert,
              "ramp": ramps.ramp_to_config(ramp), "statistics": _statistics(data.get("statsType"), custom)}
    config.update(settings)
    if background is not None:
        config["background"] = [background[0], background[1].name(rr.COLOR_ARGB)]
    if config["statistics"] == rr.VIEW:
        if rr.can_follow_view(method, background is not None):
            rr.follow_view(renderer, method, settings.get("std_factor", 2.0), settings.get("clip_low", 0.5),
                           settings.get("clip_high", 0.5), ramp, gamma, invert)
        else:
            notes.append(tr("las estadísticas de la vista no siguen al mapa con este estirado: recalcúlalas desde el panel"))
    return renderer, config


def _classify(data, layer, notes):
    band = _band(layer, data.get("bandIndex"), notes)
    items = data.get("classBreaks") or []
    if not items:
        raise ValueError(tr("La capa ráster de ArcGIS no tiene clases."))
    field = data.get("field")
    if field and field not in ("Value", "VALUE"):
        notes.append(tr("la clasificación usa el campo «{field}» de la tabla del ráster: se aplica al valor del píxel").format(field=field))
    breaks = [float(item.get("upperBound") or 0) for item in items]
    colors = [cim_color(item.get("color"), notes) or QColor("gray") for item in items]
    classification = cls.Classification(float(data.get("minimumBreak") or 0), breaks)
    labels = [item.get("label") or "" for item in items]
    renderer = rr.build_classified(layer, band, classification, colors, labels)
    # Los límites de ArcGIS se conservan tal cual; la rampa pasa por los colores exactos de las clases.
    config = {
        "renderer": "raster_classify", "method": cls.CIM_METHODS.get(str(data.get("classificationMethod")), cls.MANUAL),
        "decimals": 2, "ramp": ramps.ramp_to_config(cim_ramps.ramp_from_colors(colors)),
        "minimum": classification.minimum, "last_break": breaks[-1],
    }
    return renderer, config


def _unique(data, layer, notes):
    field = data.get("fieldName")
    if field and field.lower() != "value":
        raise ValueError(tr("Los valores únicos usan el campo «{field}» de la tabla del ráster; QGIS solo lee el valor del píxel.").format(field=field))
    entries, hidden = [], 0
    for group in data.get("groups") or []:
        for item in group.get("classes") or []:
            if item.get("visible") is False:
                hidden += 1
                continue
            color = cim_color(item.get("color"), notes) or QColor("gray")
            for value in item.get("values") or []:
                try:
                    number = float(value)
                except (TypeError, ValueError):
                    notes.append(tr("valor «{value}» no numérico omitido").format(value=value))
                    continue
                entries.append({"value": number, "color": color.name(), "label": item.get("label") or str(value)})
    if not entries:
        raise ValueError(tr("La capa ráster de ArcGIS no tiene valores únicos visibles."))
    if hidden:
        notes.append(tr("{hidden} clase(s) ocultas en ArcGIS no se dibujan").format(hidden=hidden))
    if data.get("useDefaultColor"):
        notes.append(tr("color de «todos los demás valores» del ráster omitido"))
    return rr.build_unique(layer, _band(layer, 0, notes), entries), {"renderer": "raster_unique"}


def _colormap(data, layer, notes):
    colors, values, labels = data.get("colors") or [], data.get("values") or [], data.get("labels") or []
    if not colors:
        raise ValueError(tr("El mapa de colores de ArcGIS está vacío."))
    entries = []
    for index, item in enumerate(colors):
        value = float(values[index]) if index < len(values) else float(index)
        label = labels[index] if index < len(labels) and labels[index] else cls.format_number(value, 2, trim_zeros=True)
        entries.append({"value": value, "color": (cim_color(item, notes) or QColor("gray")).name(), "label": label})
    # bandID es un número o un texto según la versión; si no es un número se usa la primera banda.
    band_id = data.get("bandID")
    band = _band(layer, band_id if isinstance(band_id, int) else 0, notes)
    return rr.build_unique(layer, band, entries), {"renderer": "raster_colormap", "colormap_file": ""}


def _discrete(data, layer, notes):
    band = _band(layer, data.get("bandIndex"), notes)
    values = rr.sample_values(layer, band)
    low, high = rr.stretch_range(values, rr.MIN_MAX)
    count = int(data.get("numColors") or 8)
    limit = max(2, min(rr.MAX_DISCRETE_COLORS, count))
    if limit != count:
        notes.append(tr("{count} colores discretos ajustados a {limit}").format(count=count, limit=limit))
    ramp = _ramp(data, notes)
    repeat = high - low < rr.MAX_REPEATED_VALUES - 1
    if not repeat:
        notes.append(tr("Discreto: el rango es demasiado amplio para repetir los colores valor por valor como ArcGIS; se reparten en intervalos"))
    renderer = rr.build_discrete(layer, band, ramp, low, high, limit, repeat=repeat)
    return renderer, {"renderer": "raster_discrete", "stretch": rr.MIN_MAX, "colors": limit, "decimals": 2, "repeat": repeat,
                      "minimum": low, "maximum": high, "ramp": ramps.ramp_to_config(ramp)}


def _rgb(data, layer, notes):
    bands, ranges, method, settings, custom_used = [], [], rr.MIN_MAX, {}, False
    for color in ("Red", "Green", "Blue"):
        if data.get(f"use{color}Band") is False:
            notes.append(tr("canal {color} apagado en ArcGIS: aquí se dibuja").format(color=color))
        band = _band(layer, data.get(f"{color.lower()}BandIndex"), notes)
        local = []
        values = rr.sample_values(layer, band)
        method, settings, low, high = _stretch_settings(data, values, local, "standardDeviationsParam")
        if method == rr.EQUALIZE:
            method = rr.MIN_MAX
            local.append(tr("la ecualización del compuesto RGB se aproxima a mínimo-máximo"))
        elif method == rr.NONE:
            low, high = rr.unstretched_range(layer, band, values)
        notes.extend(note for note in local if note not in notes)
        if data.get("useCustomStretchMinMax"):
            custom = (float(data.get(f"customStretchMin{color}") or 0), float(data.get(f"customStretchMax{color}") or 0))
            if custom[1] > custom[0]:
                low, high = custom
                custom_used = True
        bands.append(band)
        ranges.append((low, high))
    if data.get("useGammaStretch") and any(abs(float(data.get(f"gamma{c}") or 1) - 1) > 1e-6 for c in "RGB"):
        notes.append(tr("gamma del compuesto RGB omitida"))
    if data.get("invert"):
        notes.append(tr("compuesto RGB invertido: usa «Invertir» en la pestaña de la capa"))
    if data.get("useAlphaBand"):
        notes.append(tr("banda alfa omitida"))
    if data.get("saturation"):
        notes.append(tr("saturación {v} omitida: ponla en «Saturación» del panel").format(v=data['saturation']))
    renderer = rr.build_rgb(layer, bands, ranges)
    statistics = _statistics(data.get("stretchStatsType"), custom_used)
    config = {"renderer": "raster_rgb", "stretch": method, "statistics": statistics, **settings}
    if statistics == rr.VIEW and rr.can_follow_view(method, bool(data.get("displayBackgroundValue"))):
        rr.follow_view(renderer, method, settings.get("std_factor", 2.0), settings.get("clip_low", 0.5), settings.get("clip_high", 0.5))
    if data.get("displayBackgroundValue"):
        config["background"] = [float(data.get(f"backgroundValue{color}") or 0) for color in ("Red", "Green", "Blue")]
        rr.set_rgb_background(renderer, config["background"])
        notes.append(tr("el fondo del compuesto RGB queda transparente (QGIS no lo pinta de un color)"))
    return renderer, config


def _hillshade(data, layer, notes):
    multidirectional = data.get("hillShadeType") == "Multidirectional"
    if data.get("colorRamp"):
        notes.append(tr("el relieve sombreado se dibuja en grises: la rampa de color de ArcGIS se omite "
                     "(la pestaña Terreno combina relieve y color)"))
    renderer = rr.build_hillshade(layer, 1, float(data.get("azimuth") or 315), float(data.get("altitude") or 45),
                                  float(data.get("ZFactor") or data.get("zFactor") or 1), multidirectional)
    return renderer, {"renderer": "raster_hillshade"}


def _vector_field_hint(data):
    kind = "U-V" if data.get("isUVComponents") else tr("Magnitud y dirección")
    first, second = int(data.get("magnitudeBandIndex") or 0) + 1, int(data.get("directionBandIndex") or 0) + 1
    reference = tr("aritmética") if data.get("referenceSystem") == "Arithmetic" else tr("geográfica")
    symbols = {"Scalar": rr.SCALAR, "SingleArrow": rr.ARROW, "WindBarbs": rr.WIND_BARBS, "ClassifiedArrow": rr.CLASSIFIED_ARROW,
               "OceanCurrentKnots": rr.OCEAN, "OceanCurrentMetersPerSecond": rr.OCEAN}
    name = str(data.get("symbolizationType") or "SingleArrow")
    symbol = rr.BEAUFORT if name.startswith("BeaufortWind") else symbols.get(name)
    text = rr.VECTOR_SYMBOLS[symbol] if symbol else tr("{name}, sin equivalente").format(name=name)
    return tr("{kind}, bandas {first} y {second}, referencia {reference}, símbolo: {text}").format(kind=kind, first=first, second=second, reference=reference, text=text)


_BUILDERS = {
    "CIMRasterStretchColorizer": _stretch,
    "CIMRasterClassifyColorizer": _classify,
    "CIMRasterUniqueValueColorizer": _unique,
    "CIMRasterColorMapColorizer": _colormap,
    "CIMRasterDiscreteColorColorizer": _discrete,
    "CIMRasterRGBColorizer": _rgb,
    "CIMRasterShadedReliefColorizer": _hillshade,
}
