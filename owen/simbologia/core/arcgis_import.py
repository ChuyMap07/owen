"""Importación de estilos (``.stylx``) y capas (``.lyrx``) de ArcGIS Pro.

* ``.stylx``: base de datos SQLite. ArcGIS Pro 3.x guarda cada elemento en la tabla ``DATA``
  (clave ``Nombre_Categoría_Clase`` y JSON CIM comprimido con zlib); ArcGIS Pro 2.x usa la
  tabla ``ITEMS`` (columnas ``NAME``, ``CATEGORY``, ``CLASS`` y ``CONTENT``). Se leen los dos.
* ``.lyrx``: JSON CIM. Se convierten los renderizadores de símbolo único, valores únicos y
  cortes de clase (colores o símbolos graduados) a los equivalentes nativos de QGIS.

El plugin **no incluye** estilos de Esri: solo lee los archivos que el usuario ya tiene.
"""

import json
import os
import re
import sqlite3
import zlib

from ..compat import geometry_kind
from . import cim, cim_ramps, class_details, class_table, north_arrows, renderers
from .expressions import NULL_LABEL, NORMALIZE_FIELD, NORMALIZE_LOG, NORMALIZE_NONE, NORMALIZE_PERCENT
from . import classification as cls
from .classification import DEFAULT_SAMPLE_SIZE
from .expressions import EXCLUDED_VALUE, OUT_OF_RANGE_VALUE
from .expressions import guarded_expression, normalized_expression, unique_values_expression, value_expression
from ..i18n import tr

#: Clases de elemento de un .stylx que son símbolos.
SYMBOL_CLASSES = {3: cim.POINT, 4: cim.LINE, 5: cim.POLYGON}
ARCGIS_NULL = "<Null>"
#: Otros elementos que se importan. Se reconocen por su tipo CIM: el número de clase no está documentado.
RAMP, COLOR, TEXT, LABEL = "ramp", "color", "text", "label"
COLOR_TYPES = ("CIMSpotColor", "CIMRGBColor", "CIMCMYKColor", "CIMHSVColor", "CIMHSLColor", "CIMGrayColor", "CIMLABColor")


# ---------------------------------------------------------------------------
# .stylx
# ---------------------------------------------------------------------------

def decode(content):
    if content is None:
        return None
    if isinstance(content, (bytes, memoryview)):
        raw = bytes(content)
        try:
            raw = zlib.decompress(raw)
        except zlib.error:
            pass
        text = raw.decode("utf-8", errors="ignore")
    else:
        text = str(content)
    text = text.strip().lstrip("﻿")
    return json.JSONDecoder().raw_decode(text)[0]


def iter_stylx(path):
    """Recorre un ``.stylx`` sin cargarlo entero (el de ArcGIS Pro pesa cientos de MB): da ``(número, total, elemento)``.

    ``elemento`` es ``{"name", "category", "kind", "type", "cim", "key"}``; ``kind`` es ``None`` si es de un tipo que no se convierte.
    """
    if not os.path.isfile(path):
        raise ValueError(tr("No existe el archivo {path}").format(path=path))
    uri = "file:" + os.path.abspath(path).replace("\\", "/").replace("?", "%3f").replace("#", "%23") + "?mode=ro"
    try:
        connection = sqlite3.connect(uri, uri=True)
    except sqlite3.Error as error:
        raise ValueError(tr("No se pudo abrir el estilo: {error}").format(error=error)) from error
    try:
        tables = {row[0].upper() for row in connection.execute("select name from sqlite_master where type='table'")}
        table = "ITEMS" if "ITEMS" in tables else "DATA"
        if table not in tables:
            raise ValueError(tr("El archivo no parece un estilo de ArcGIS Pro (.stylx)."))
        total = connection.execute(f"select count(*) from {table}").fetchone()[0]  # nosec B608
        columns = "NAME, CATEGORY, CLASS, CONTENT" if table == "ITEMS" else "KEY, CONTENT"
        for number, row in enumerate(connection.execute(f"select {columns} from {table}"), 1):  # nosec B608
            if table == "ITEMS":
                name, category, klass, content = str(row[0]), row[1] or "", int(row[2] or 0), row[3]
            else:
                parts, content = str(row[0]).rsplit("_", 2), row[1]
                if len(parts) == 3 and parts[2].isdigit():
                    name, category, klass = parts[0], parts[1], int(parts[2])
                else:
                    name, category, klass = str(row[0]), "", 0
            try:
                data = decode(content)
            except (ValueError, TypeError):
                yield number, total, {"name": name, "category": category, "kind": None, "type": "ilegible", "cim": None}
                continue
            kind, type_name = _other_kind(data), str(data.get("type", "")) if isinstance(data, dict) else ""
            if type_name == "CIMMarkerNorthArrow":  # flecha de norte de una composición: por dentro es un símbolo de punto
                data = (data.get("pointSymbol") or {}).get("symbol") or {}
            yield number, total, {"name": name, "category": category, "kind": SYMBOL_CLASSES.get(klass) or kind, "type": type_name, "cim": data,
                                 "key": str(row[0])}
    except sqlite3.Error as error:
        raise ValueError(tr("No se pudo leer el estilo: {error}").format(error=error)) from error
    finally:
        connection.close()


def read_stylx(path):
    """Símbolos, esquemas de color y colores de un ``.stylx``: ``[{"name", "category", "kind", "cim"}]``.

    Devuelve ``(elementos, omitidos)``; ``omitidos`` cuenta lo demás (etiquetas, leyendas…) y lo que
    no se pudo leer.
    """
    items, skipped = [], 0
    for _number, _total, item in iter_stylx(path):
        if item["kind"] in (None, TEXT, LABEL):
            skipped += 1
        else:
            items.append(item)
    return items, skipped


def _other_kind(data):
    kind = str(data.get("type", "")) if isinstance(data, dict) else ""
    if kind.endswith("ColorRamp"):
        return RAMP
    if kind in cim.SYMBOL_TYPES:  # hay símbolos guardados sin número de clase
        return cim.SYMBOL_TYPES[kind]
    if kind == "CIMMarkerNorthArrow" or kind in north_arrows.TYPES:
        return cim.POINT
    if kind == "CIMTextSymbol":
        return TEXT
    if kind in ("CIMStandardLabelPlacementProperties", "CIMMaplexLabelPlacementProperties"):
        return LABEL
    return COLOR if kind in COLOR_TYPES else None


def text_format(data, notes):
    """``CIMTextSymbol`` → ``QgsTextFormat``."""
    from . import labels

    config, more = labels.from_cim_label_class({"textSymbol": {"symbol": dict(data, callout=None)}}, "point")
    notes.extend(more)
    text = config["format"]
    callout = data.get("callout") or {}
    if callout:
        text.setBackground(_text_background(callout, text, notes))
    return text


def _text_background(callout, text, notes):
    """Fondo de un texto: escudo (símbolo de punto) o recuadro (símbolo de polígono), del tamaño del texto más su margen."""
    from qgis.PyQt.QtCore import QSizeF
    from qgis.core import QgsTextBackgroundSettings

    background = QgsTextBackgroundSettings()
    margin = callout.get("margin") or {}
    size = QSizeF(*(float(margin.get(a) or 0) / 2 + float(margin.get(b) or 0) / 2 for a, b in (("left", "right"), ("top", "bottom"))))
    shapes = getattr(QgsTextBackgroundSettings, "ShapeType", QgsTextBackgroundSettings)
    if callout.get("pointSymbol"):
        background.setType(shapes.ShapeMarkerSymbol)
        background.setMarkerSymbol(cim.convert_symbol(callout["pointSymbol"], notes))
        size = QSizeF(2, 2)
    elif callout.get("backgroundSymbol"):
        background.setType(shapes.ShapeRectangle)
        background.setFillSymbol(cim.convert_symbol(callout["backgroundSymbol"], notes))
        if callout.get("type") == "CIMBalloonCallout":
            notes.append(tr("globo de texto aproximado a un recuadro"))
    else:
        notes.append(tr("llamada {kind} omitida").format(kind=callout.get('type')))
        return background
    background.setEnabled(True)
    background.setSizeType(getattr(QgsTextBackgroundSettings, "SizeType", QgsTextBackgroundSettings).SizeBuffer)
    background.setSize(size)
    background.setSizeUnit(text.sizeUnit())
    return background


def label_settings(data, notes):
    """Propiedades de colocación de etiquetas → ``QgsPalLayerSettings`` (sin campo: se elige al usarlas)."""
    from . import labels

    maplex = "Maplex" in data["type"]
    kind = {"Line": "line", "Polygon": "polygon"}.get(str(data.get("featureType")), "point")
    key = "maplexLabelPlacementProperties" if maplex else "standardLabelPlacementProperties"
    config, more = labels.from_cim_label_class({"expression": "$feature.x", key: data}, kind, maplex)
    notes.extend(more)
    settings = labels.build_settings(config, kind, notes)
    settings.fieldName, settings.isExpression = "", False
    return settings


def _unique_name(existing, name):
    if name not in existing:
        return name
    index = 2
    while f"{name} ({index})" in existing:
        index += 1
    return f"{name} ({index})"


def import_stylx(path, style):
    """Convierte los símbolos de un ``.stylx`` y los agrega al estilo de QGIS.

    Cada símbolo se etiqueta con ``ArcGIS: <archivo>`` y con su categoría, para encontrarlos
    en la galería. Los esquemas de color quedan en las rampas del mismo estilo. Los colores sueltos
    se devuelven en ``colors``: QGIS los guarda en paletas, no en estilos (ver :func:`save_palette`).
    Devuelve un reporte con lo importado, lo aproximado y lo que falló.
    """
    from qgis.core import QgsStyle

    entities = getattr(QgsStyle, "StyleEntity", None)
    symbol_entity = getattr(entities, "SymbolEntity", None) or QgsStyle.SymbolEntity
    ramp_entity = getattr(entities, "ColorrampEntity", None) or QgsStyle.ColorrampEntity
    items, skipped = read_stylx(path)
    file_tag = "ArcGIS: " + os.path.splitext(os.path.basename(path))[0]
    report = {"tag": file_tag, "imported": [], "approximated": [], "failed": [], "skipped": skipped,
              "ramps": [], "colors": []}
    for item in items:
        notes = []
        try:
            if item["kind"] == COLOR:
                report["colors"].append((cim.cim_color(item["cim"], notes), item["name"]))
                continue
            if item["kind"] == RAMP:
                converted = cim_ramps.style_ramp(item["cim"], notes)
                if converted is None:
                    report["failed"].append((item["name"], tr("el esquema de color no define colores")))
                    continue
            else:
                converted = cim.convert_symbol(item["cim"], notes)
        except cim.CimError as error:
            report["failed"].append((item["name"], str(error)))
            continue
        except Exception as error:  # un símbolo raro no debe detener la importación; queda en el reporte
            report["failed"].append((item["name"], tr("error inesperado: {name}: {error}").format(name=type(error).__name__, error=error)))
            continue
        if item["kind"] == RAMP:
            name, entity, imported = _unique_name(set(style.colorRampNames()), item["name"]), ramp_entity, report["ramps"]
            saved = style.addColorRamp(name, converted, True)
        else:
            name, entity, imported = _unique_name(set(style.symbolNames()), item["name"]), symbol_entity, report["imported"]
            saved = style.addSymbol(name, converted, True)
        if not saved:
            report["failed"].append((item["name"], tr("QGIS no pudo guardarlo")))
            continue
        tags = [file_tag] + ([item["category"]] if item["category"] else [])
        style.tagSymbol(entity, name, tags)
        imported.append(name)
        if notes:
            report["approximated"].append((name, sorted(set(notes))))
    return report


def save_palette(title, colors, folder=None, registry=None, in_menu=True):
    """Guarda ``[(QColor, nombre)]`` como paleta de QGIS, visible en los selectores de color.

    Si ya hay una paleta con ese título (el mismo estilo importado antes), se reemplaza. El formato
    de paleta (GPL) no guarda la transparencia. Devuelve la ruta del archivo.
    """
    from qgis.core import QgsApplication, QgsUserColorScheme

    folder = folder or os.path.join(QgsApplication.qgisSettingsDirPath(), "palettes")
    registry = registry or QgsApplication.colorSchemeRegistry()
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, re.sub(r'[<>:"/\\|?*]', "_", title) + ".gpl")
    scheme = QgsUserColorScheme(path)
    scheme.setName(title)
    if not scheme.setColors(colors):
        raise ValueError(tr("No se pudo guardar la paleta en {path}").format(path=path))
    for old in [s for s in registry.schemes() if s.schemeName() == title]:
        registry.removeColorScheme(old)
    scheme.setShowSchemeInMenu(in_menu)
    registry.addColorScheme(scheme)
    return path


# ---------------------------------------------------------------------------
# .lyrx
# ---------------------------------------------------------------------------

def read_lyrx(path):
    try:
        with open(path, encoding="utf-8-sig") as handle:
            return json.load(handle)
    except (OSError, ValueError) as error:
        raise ValueError(tr("No se pudo leer la capa de ArcGIS: {error}").format(error=error)) from error


def _feature_layer_definition(document):
    definitions = document.get("layerDefinitions") or ([document] if document.get("renderer") else [])
    for definition in definitions:
        if definition.get("renderer"):
            return definition
    raise ValueError(tr("El archivo .lyrx no contiene una capa de entidades con simbología."))


def _symbol(reference, notes, label=""):
    if not reference:
        raise ValueError(tr("La clase «{label}» no tiene símbolo.").format(label=label))
    local = []
    symbol = cim.convert_symbol(reference, local)
    notes.extend(f"{label}: {note}" if label else note for note in local)
    return symbol


def cast_value(value, field):
    """Valor de texto de ArcGIS → tipo del campo de QGIS (los nulos se marcan como ``None``)."""
    if value is None or value == ARCGIS_NULL:
        return None
    if field is not None and field.isNumeric():
        try:
            number = float(value)
            return int(number) if number.is_integer() and "int" in field.typeName().lower() else number
        except (TypeError, ValueError):
            return value
    return value


def _check_fields(layer, names):
    missing = [name for name in names if layer.fields().indexFromName(name) < 0]
    if missing:
        raise ValueError(tr("La capa no tiene los campos de la capa de ArcGIS: ") + ", ".join(missing))


def renderer_from_lyrx(path, layer):
    """``(renderizador, configuración del panel, notas)`` para aplicar un ``.lyrx`` a ``layer``."""
    from . import drawing, level_cim, lyrx_vector, scale_sizes, variation, visual_variables

    document = read_lyrx(path)
    definition = _feature_layer_definition(document)
    binaries = document.get("binaryReferences") or []
    data = dict(definition["renderer"])
    kind = data.get("type")
    notes = []

    if kind == "CIMSimpleRenderer":
        symbol = _symbol(data.get("symbol"), notes)
        _check_kind(symbol, layer)
        renderer, config = renderers.build_single_symbol(symbol), {"renderer": "single_symbol"}
        config.update({key: data[key] for key in ("label", "description") if data.get(key)})
    elif lyrx_vector.supports(data):
        renderer, config, diagram = lyrx_vector.build(data, layer, notes)
        if diagram is not None:
            config["diagram"] = diagram  # lo aplica quien pone el renderizador en la capa; no se guarda
    elif kind == "CIMUniqueValueRenderer":
        renderer, config, notes = _unique_values(data, layer, notes, binaries)
    elif kind == "CIMClassBreaksRenderer":
        renderer, config, notes = _class_breaks(data, layer, notes, binaries)
    elif kind == "CIMDictionaryRenderer":
        raise ValueError(_dictionary_hint(data))
    else:
        raise ValueError(tr("El renderizador {kind} todavía no se puede importar.").format(kind=kind))

    variations = visual_variables.variations_from_cim(data.get("visualVariables"), layer, geometry_kind(layer), notes)
    if variations:
        variation.apply_to_renderer(renderer, geometry_kind(layer), variations)
        config["variations"] = variations
    scale_config, scale_notes = scale_sizes.config_from_cim(_symbol_references(data))
    notes.extend(scale_notes)
    if scale_config:
        scale_sizes.apply_to_renderer(renderer, scale_config)
        config["scale_sizes"] = scale_config
    if definition.get("layerMasks") or definition.get("featureMasks"):
        notes.append(tr("enmascaramiento: elige las capas de máscara en la pestaña Dibujo"))
    order = drawing.order_from_cim(definition.get("featureSortInfos"), layer, notes)
    filters = drawing.filters_from_cim(definition, layer, notes)
    if filters and kind in ("CIMHeatMapRenderer", "CIMDotDensityRenderer"):
        notes.append(tr("filtros de visualización omitidos: esta simbología no los admite"))
        filters = []
    levels = level_cim.from_cim(definition, renderer, notes)
    if order or filters or levels:
        config["drawing"] = {"filters": filters, "symbol_levels": levels is not None, "levels": levels, "order": order}
        drawing.apply_drawing(renderer, config["drawing"])
    else:
        drawing.apply_order(renderer, [])
    return renderer, config, notes


def _symbol_references(data):
    """``CIMSymbolReference`` de las clases de un renderizador (o la única, si es de símbolo único)."""
    if data.get("breaks"):
        return [item.get("symbol") for item in data["breaks"]]
    if data.get("groups"):
        return [item.get("symbol") for group in data["groups"] for item in group.get("classes") or []]
    return [data.get("symbol")]


def raster_renderer_from_lyrx(path, layer):
    """``(renderizador, configuración del panel, notas)`` para aplicar un ``.lyrx`` ráster a ``layer``."""
    from . import lyrx_raster

    definition = lyrx_raster.raster_definition(read_lyrx(path))
    return lyrx_raster.renderer_from_colorizer(definition["colorizer"], layer)


def _dictionary_hint(data):
    """El estilo del diccionario no viene en el .lyrx: se dice qué estilo y qué campos elegir en el panel."""
    fields = [f"{item.get('key')} = {item.get('value')}" for item in data.get("fieldMap") or [] if item.get("value")]
    scaling = (data.get("scalingExpressionInfo") or {}).get("expression")
    extra = tr(". Escalar por: {scaling}").format(scaling=scaling) if scaling else ""
    return (tr("El .lyrx usa el diccionario «{v}», que no va dentro del archivo: importa su .stylx en la Galería y "
               "elige «Diccionario» con estos campos: ").format(v=data.get('dictionaryName') or tr('sin nombre')) + (", ".join(fields) or tr("(no los indica)")) + extra)


def _check_kind(symbol, layer):
    if not renderers.is_compatible(symbol, layer):
        raise ValueError(tr("Los símbolos de la capa de ArcGIS no corresponden a la geometría de esta capa."))


def _class_details(item, layer, notes, binaries):
    def convert(reference):
        symbol = _symbol(reference, notes, item.get("label", ""))
        _check_kind(symbol, layer)
        return symbol

    return class_details.from_cim(item, geometry_kind(layer), notes, convert, binaries)


def _unique_values(data, layer, notes, binaries=()):
    fields = [name for name in data.get("fields") or [] if name]
    if not fields:
        raise ValueError(tr("La capa de ArcGIS no indica los campos de los valores únicos."))
    _check_fields(layer, fields)
    qgis_fields = [layer.fields().field(name) for name in fields]
    classes = []
    has_nulls = False
    groups = data.get("groups") or []
    # Un único grupo titulado con el nombre del campo es el encabezado automático de ArcGIS: no se trae.
    show_headings = len(groups) > 1 or any(g.get("heading") not in fields for g in groups)
    for group in groups:
        for item in group.get("classes") or []:
            values = []
            for value in item.get("values") or []:
                field_values = value.get("fieldValues") or []
                if len(fields) == 1:
                    cast = cast_value(field_values[0] if field_values else None, qgis_fields[0])
                    has_nulls = has_nulls or cast is None
                    values.append(NULL_LABEL if cast is None else cast)
                else:
                    parts = [NULL_LABEL if v in (None, ARCGIS_NULL) else str(v) for v in field_values]
                    values.append(", ".join(parts))
            if not values:
                continue
            symbol = _symbol(item.get("symbol"), notes, item.get("label", ""))
            _check_kind(symbol, layer)
            classes.append(
                {"values": values, "symbol": symbol, "label": item.get("label", ""), "visible": item.get("visible", True),
                 "heading": (group.get("heading") or "") if show_headings else "",
                 **_class_details(item, layer, notes, binaries)}
            )
    if not classes:
        raise ValueError(tr("La capa de ArcGIS no tiene clases de valores únicos."))
    other = None
    if data.get("useDefaultSymbol") and data.get("defaultSymbol"):
        other = (_symbol(data.get("defaultSymbol"), notes, tr("otros")), data.get("defaultLabel") or renderers.OTHER_VALUES_LABEL)
    expression = unique_values_expression(fields, has_nulls)
    classes = [class_details.native(item) for item in class_table.arrange(classes)]
    renderer = renderers.build_unique_values(expression, class_table.with_headings(classes), other)
    ramp = cim_ramps.style_ramp(data["colorRamp"], notes) if data.get("colorRamp") else None
    if ramp is not None:
        renderer.setSourceColorRamp(ramp.clone())
    config = {"renderer": "unique_values", "fields": fields, "expression": None}
    if any(item["patch"] for item in classes):
        config["patches"] = [item["patch"] for item in classes]
    return renderer, config, notes


NORMALIZATIONS = {
    "Nothing": NORMALIZE_NONE,
    # Nombres de la especificación del CIM (enumeration DataNormalizationMethod).
    "Field": NORMALIZE_FIELD,
    "Log": NORMALIZE_LOG,
    "PercentOfTotal": NORMALIZE_PERCENT,
    "ByField": NORMALIZE_FIELD,
    "ByLog": NORMALIZE_LOG,
    "ByPercentOfTotal": NORMALIZE_PERCENT,
}


def _class_breaks(data, layer, notes, binaries=()):
    field = data.get("field")
    if not field:
        raise ValueError(tr("La capa de ArcGIS no indica el campo de clasificación."))
    _check_fields(layer, [field])
    mode = NORMALIZATIONS.get(data.get("normalizationType", "Nothing"), NORMALIZE_NONE)
    normalization_field = data.get("normalizationField") if mode == NORMALIZE_FIELD else None
    if normalization_field:
        _check_fields(layer, [normalization_field])
    expression = normalized_expression(field, False, mode, normalization_field)
    exclusion = _exclusion(data, layer, notes)
    ranges, patches = [], []
    critical = None
    background = None
    if data.get("classBreakType") == "GraduatedSymbol" and data.get("backgroundSymbol") and geometry_kind(layer) == "polygon":
        background = _symbol(data["backgroundSymbol"], notes, tr("fondo"))
    lower = float(data.get("minimumBreak", 0) or 0)
    for item in data.get("breaks") or []:
        upper = float(item.get("upperBound"))
        symbol = _symbol(item.get("symbol"), notes, item.get("label", ""))
        if background is not None and hasattr(symbol, "size"):  # polígonos: marcador en el centro sobre el fondo
            symbol = renderers.sized_symbol(symbol, "polygon", symbol.size(), background)
        _check_kind(symbol, layer)
        if item.get("criticalBreak"):
            critical = len(ranges)
        details = _class_details(item, layer, notes, binaries)
        patches.append(details["patch"])
        ranges.append(
            class_details.native({"lower": lower, "upper": upper, "symbol": symbol, "label": item.get("label", ""), **details})
        )
        lower = upper
    if not ranges:
        raise ValueError(tr("La capa de ArcGIS no tiene clases."))
    limits = (ranges[0]["lower"], ranges[-1]["upper"])
    show_excluded = bool(exclusion and data.get("useExclusionSymbol") and data.get("exclusionSymbol"))
    show_outside = bool(data.get("useDefaultSymbol") and data.get("defaultSymbol"))
    for shown, value, key, label in (
        (show_excluded, EXCLUDED_VALUE, "exclusion", renderers.EXCLUDED_LABEL),
        (show_outside, OUT_OF_RANGE_VALUE, "default", renderers.OUT_OF_RANGE_LABEL),
    ):
        if shown:
            label = data.get(f"{key}Label") or label
            symbol = _symbol(data[f"{key}Symbol"], notes, label)
            _check_kind(symbol, layer)
            ranges.append(renderers.special_range(value, {"symbol": symbol, "label": label}))
    if exclusion or show_outside:
        value = value_expression(field, False, mode, normalization_field)
        expression = guarded_expression(value, exclusion, limits if show_outside else None, show_excluded)
    size_mode = data.get("classBreakType") == "GraduatedSymbol"
    renderer = renderers.build_graduated(expression, ranges, None, size_mode)
    config = {
        "renderer": "graduated_symbols" if size_mode else "graduated_colors",
        "source": field,
        "source_is_expression": False,
        "normalization": [mode, normalization_field],
        "exclusion": exclusion,
        "critical": critical,
        "color_target": data.get("polygonSymbolColorTarget") or "Fill",
        "sample_size": int(data.get("sampleSize") or DEFAULT_SAMPLE_SIZE),
    }
    # El método es lo que muestra el panel; los cortes y colores ya vienen en las clases.
    config["method"] = cls.CIM_METHODS.get(str(data.get("classificationMethod")), cls.MANUAL)
    number = data.get("numberFormat") or {}
    if number.get("roundingOption") == "esriRoundNumberOfDecimals":
        config["decimals"] = max(0, min(10, int(number.get("roundingValue") or 0)))
    config["always_labels"] = bool(data.get("alwaysUpdateClassLabels"))
    ramp = None if size_mode else cim_ramps.ramp_from_cim(data.get("colorRamp"), notes)
    if ramp is not None:
        renderer.setSourceColorRamp(ramp.clone())
    if any(patches):
        config["patches"] = patches
    return renderer, config, notes


def _exclusion(data, layer, notes):
    """``exclusionClause`` (SQL) como expresión de QGIS; si QGIS no la entiende, se avisa y se omite."""
    from qgis.core import QgsExpression

    clause = (data.get("exclusionClause") or "").strip()
    if not clause:
        return ""
    expression = QgsExpression(clause)
    if expression.hasParserError():
        notes.append(tr("exclusión de datos no convertida ({clause}): {parserErrorString}").format(clause=clause, parserErrorString=expression.parserErrorString()))
        return ""
    _check_fields(layer, sorted(expression.referencedColumns()))
    return clause


def labels_from_lyrx(path, layer):
    """Clases de etiqueta del ``.lyrx`` → ``(config o lista de configs, notas)``; ``None`` si no hay ninguna visible.

    Con una sola clase sin filtro devuelve un dict (etiquetado simple); si no, una lista (por reglas, cada
    una con su ``whereClause`` como filtro). Las clases apagadas (``visibility``) se importan apagadas.
    """
    from . import labels

    definition = _feature_layer_definition(read_lyrx(path))
    maplex = str(definition.get("labelEngine", "")).lower() == "maplex"
    configs, notes = [], []
    for label_class in definition.get("labelClasses") or []:
        if label_class.get("expression"):
            config, class_notes = labels.from_cim_label_class(label_class, geometry_kind(layer), maplex)
            config["enabled"] = bool(label_class.get("visibility", True))
            configs.append(config)
            notes.extend(class_notes)
    if not any(config["enabled"] for config in configs):
        return None
    return (configs[0] if len(configs) == 1 and not configs[0].get("filter") else configs), notes


def blend_from_lyrx(path, layer):
    """Pone en la capa los modos de combinación del ``.lyrx`` (``blendingMode`` y ``featureBlendingMode``). Devuelve las notas."""
    from . import blend, lyrx_raster
    from ..compat import is_raster

    document = read_lyrx(path)
    return blend.apply_cim(layer, lyrx_raster.raster_definition(document) if is_raster(layer) else _feature_layer_definition(document))


def layer_effects_from_lyrx(path):
    """Efectos de capa del ``.lyrx`` (``enableLayerEffects`` + ``layerEffects[].effects``) → lista de efectos CIM."""
    definition = _feature_layer_definition(read_lyrx(path))
    if not definition.get("enableLayerEffects"):
        return []
    effects = []
    for group in definition.get("layerEffects") or []:
        effects.extend(e for e in group.get("effects") or [] if e.get("enabled", True))
    return effects
