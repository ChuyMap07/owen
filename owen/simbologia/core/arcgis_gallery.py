"""Galería de ArcGIS Pro dentro de QGIS, armada en la computadora del usuario.

El complemento **no incluye** contenido de Esri: :func:`build` lee el estilo que instala el ArcGIS Pro del propio usuario
(``Resources/Styles/Styles.stylx``), lo convierte y guarda el resultado solo en su perfil de QGIS.

El resultado (:func:`library_path`) es una base de estilos normal de QGIS con una tabla extra, ``sa_index``, para listar y buscar sin
cargar los miles de símbolos: cada uno se lee cuando se va a dibujar.
"""

import json
import os
import re
import sqlite3
import zlib

from . import arcgis_3d, arcgis_import, cim, cim_ramps, north_arrows
from .arcgis_import import COLOR, LABEL, RAMP, TEXT
from ..i18n import tr

TAG = "ArcGIS Pro"
#: Sube al mejorar la conversión: avisa que conviene volver a traer la galería.
FORMAT = 2
_TABLES = {"symbol": ("symbol", "tagmap", "symbol_id"), RAMP: ("colorramp", "ctagmap", "colorramp_id")}


# -- Dónde está cada cosa ------------------------------------------------------------------

def install_dirs():
    """Carpetas de ArcGIS Pro en esta computadora, según el registro de Windows."""
    folders = []
    try:
        import winreg
    except ImportError:  # solo existe en Windows, igual que ArcGIS Pro
        return folders
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(root, r"SOFTWARE\ESRI\ArcGISPro") as key:
                folders.append(winreg.QueryValueEx(key, "InstallDir")[0])
        except OSError:  # esa rama no lo tiene: se prueba la otra
            continue
    return list(dict.fromkeys(folders))


def installed_style():
    """Ruta del estilo que trae ArcGIS Pro, o ``None`` si no está instalado."""
    for folder in install_dirs():
        path = os.path.join(folder, "Resources", "Styles", "Styles.stylx")
        if os.path.isfile(path):
            return path
    return None


def library_path():
    from qgis.core import QgsApplication

    return os.path.join(QgsApplication.qgisSettingsDirPath(), "simbologia_avanzada", "galeria_arcgis_pro.db")


# -- Conversión -------------------------------------------------------------------------------

def _xml(tag_writer):
    from qgis.PyQt.QtXml import QDomDocument
    from qgis.core import QgsReadWriteContext

    document = QDomDocument("galeria")
    document.appendChild(tag_writer(document, QgsReadWriteContext()))
    return document.toString()


def _symbol_xml(name, symbol):
    from qgis.core import QgsSymbolLayerUtils

    return _xml(lambda document, context: QgsSymbolLayerUtils.saveSymbol(name, symbol, document, context))


def _ramp_xml(name, ramp):
    from qgis.core import QgsSymbolLayerUtils

    return _xml(lambda document, context: QgsSymbolLayerUtils.saveColorRamp(name, ramp, document))


class _Names:
    """Nombres únicos: el repetido lleva su categoría (``Hotel (POI-Small)``) y, si hace falta, un número."""

    def __init__(self):
        self.used = set()

    def pick(self, name, category):
        for option in (name, f"{name} ({category})" if category else name):
            if option not in self.used:
                break
        else:
            base, index = option, 2
            while option in self.used:
                option, index = f"{base} {index}", index + 1
        self.used.add(option)
        return option


def build(source, target=None):
    """Convierte ``source`` (``.stylx``) y guarda la galería en ``target``. Es un generador: da ``(hechos, total)``.

    Termina dando el reporte (``dict``). Trabaja sobre un archivo temporal, así que si se interrumpe queda la galería anterior.
    """
    from qgis.core import QgsStyle

    target = target or library_path()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    working = target + ".tmp"
    if os.path.exists(working):
        os.remove(working)
    style = QgsStyle()  # QGIS crea las tablas; se llenan en una sola transacción, que es mucho más rápido que una por símbolo
    if not style.createDatabase(working):
        raise ValueError(tr("No se pudo crear la galería en {working}: {errorString}").format(working=working, errorString=style.errorString()))
    del style
    report = {"counts": {}, "approximated": [], "failed": [], "skipped": {}, "colors": {}, "texts": [], "labels": []}
    connection = sqlite3.connect(working)
    try:
        connection.execute("CREATE TABLE sa_info(key TEXT PRIMARY KEY, value TEXT)")
        connection.execute("CREATE TABLE sa_source(name TEXT PRIMARY KEY, cim TEXT)")  # lo que hace falta para armar el símbolo al aplicarlo
        connection.execute("CREATE TABLE sa_index(kind TEXT, name TEXT, label TEXT, category TEXT, position INTEGER)")
        names, tags = {}, {}
        for done, total, item in arcgis_import.iter_stylx(source):
            if item is not None:
                load_fonts(item["cim"], source)
                _add(connection, item, done, names, tags, report)
            if done % 5 == 0 or done == total:
                yield done, total
        stamp = os.stat(source)
        for key, value in (("source", source), ("modified", int(stamp.st_mtime)), ("format", FORMAT)):
            connection.execute("INSERT INTO sa_info VALUES (?, ?)", (key, str(value)))
        connection.commit()
    except BaseException:  # también si se cancela (GeneratorExit): no se deja el archivo a medias
        connection.close()
        os.remove(working)
        raise
    connection.close()
    close_library()
    os.replace(working, target)
    yield report


def _add(connection, item, position, names, tags, report):
    kind, notes = item["kind"], []
    if kind is None:
        report["skipped"][item["type"]] = report["skipped"].get(item["type"], 0) + 1
        return
    label, building = item["name"], arcgis_3d.building(item["cim"])
    try:
        if kind == COLOR:
            report["colors"].setdefault(_palette(item["cim"]), []).append((cim.cim_color(item["cim"], notes), label))
            return
        if kind in (TEXT, LABEL):
            converted = arcgis_import.text_format(item["cim"], notes) if kind == TEXT else arcgis_import.label_settings(item["cim"], notes)
            report["texts" if kind == TEXT else "labels"].append((label, item["category"], converted))
        elif kind == RAMP:
            converted = cim_ramps.style_ramp(item["cim"], notes)
            if converted is None:
                raise cim.CimError(tr("el esquema de color no define colores"))
            if "CMYK" in str((item["cim"].get("colorSpace") or {}).get("url")):
                label += " (CMYK)"
                notes.append(tr("colores CMYK sin perfil de color: pueden verse más vivos que en ArcGIS Pro"))
        else:
            converted = cim.convert_symbol(arcgis_3d.footprint(building) if building else item["cim"], notes)
            if building:
                notes.append(tr("edificio por reglas: en 3D se arma con las medidas de ArcGIS Pro; en el mapa, su huella"))
    except cim.CimError as error:
        report["failed"].append((label, str(error)))
        return
    except Exception as error:  # un elemento raro no detiene lo demás: queda en el reporte
        report["failed"].append((label, tr("error inesperado: {name}: {error}").format(name=type(error).__name__, error=error)))
        return
    report["counts"][kind] = report["counts"].get(kind, 0) + 1
    if notes:
        report["approximated"].append((label, sorted(set(notes))))
    if kind in (TEXT, LABEL):
        return
    table, tag_table, column = _TABLES[RAMP if kind == RAMP else "symbol"]
    name = names.setdefault(table, _Names()).pick(label, item["category"])
    xml = _ramp_xml(name, converted) if kind == RAMP else _symbol_xml(name, converted)
    row = connection.execute(f"INSERT INTO {table}(name, xml, favorite) VALUES (?, ?, 0)", (name, xml)).lastrowid  # nosec B608
    connection.execute("INSERT INTO sa_index VALUES (?, ?, ?, ?, ?)", (kind, name, label, item["category"], position))
    source = _kept_source(item, building)
    if source:
        connection.execute("INSERT INTO sa_source VALUES (?, ?)", (name, json.dumps(source)))
    for tag in [TAG] + ([item["category"]] if item["category"] else []):
        if tag not in tags:
            tags[tag] = connection.execute("INSERT INTO tag(name) VALUES (?)", (tag,)).lastrowid
        connection.execute(f"INSERT INTO {tag_table}(tag_id, {column}) VALUES (?, ?)", (tags[tag], row))  # nosec B608


def _kept_source(item, building):
    """Lo que hace falta para armar el símbolo al aplicarlo, o ``None`` si basta el ya convertido."""
    if item["type"] in north_arrows.TYPES:
        return item["cim"]
    if building:
        return {"type": "building", "name": building, "key": item["key"]}
    return arcgis_3d.model_source(item["cim"]) if arcgis_3d.is_model(item["cim"]) else None


def load_fonts(data, source):
    """Carga para esta sesión las fuentes de ArcGIS Pro que usan los textos de una flecha de norte y Windows no tiene.

    Las letras quedan convertidas en contornos dentro del símbolo: después ya no hace falta la fuente.
    """
    if not isinstance(data, dict) or data.get("type") not in north_arrows.TYPES:
        return
    from qgis.PyQt.QtGui import QFontDatabase, QRawFont

    from ..compat import font_families

    wanted = set(re.findall(r'"fontFamilyName": "([^"]+)"', json.dumps(data, ensure_ascii=False))) - set(font_families())
    folder = os.path.join(os.path.dirname(os.path.dirname(source or "")), "Fonts")
    if not wanted or not os.path.isdir(folder):
        return
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if any(name.startswith(family) for family in wanted) and QRawFont(path, 10).familyName() in wanted:
            QFontDatabase.addApplicationFont(path)


def _palette(color):
    """Paleta en la que va un color: los especiales, por su libro de tintas; los demás, juntos."""
    if color.get("type") != "CIMSpotColor":
        return ""
    book = (color.get("colorSpace") or {}).get("bookID") or tr("Tintas")
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", book)
    return words[:1].upper() + words[1:]  # pantoneSolidCoated: Pantone Solid Coated


def install_extras(report, style=None, save_palette=None):
    """Lo que QGIS guarda en otra parte: colores en paletas; estilos de texto y de colocación, en los estilos del usuario.

    Al repetirlo, reemplaza lo que ya había puesto. Devuelve ``(nombre, motivo)`` de lo que no se pudo guardar.
    """
    from qgis.core import QgsStyle

    style, save_palette = style or QgsStyle.defaultStyle(), save_palette or arcgis_import.save_palette
    failed = []
    for book, colors in report["colors"].items():
        try:  # los libros de tintas tienen miles de colores: no se ponen en el menú rápido, solo en el selector de color
            save_palette(f"{TAG}: {book}" if book else TAG, colors, in_menu=not book)
        except (OSError, ValueError) as error:
            failed.append((book or tr("Colores"), str(error)))
    entities = getattr(QgsStyle, "StyleEntity", QgsStyle)
    for key, entity, existing, add, remove in (
        ("texts", entities.TextFormatEntity, style.textFormatNames, style.addTextFormat, style.removeTextFormat),
        ("labels", entities.LabelSettingsEntity, style.labelSettingsNames, style.addLabelSettings, style.removeLabelSettings),
    ):
        for name in [n for n in existing() if TAG in style.tagsOfSymbol(entity, n)]:
            remove(name)
        used = _Names()
        used.used = set(existing())
        for label, category, value in report[key]:
            name = used.pick(label, category)
            if not add(name, value, True):
                failed.append((label, tr("QGIS no pudo guardarlo")))
                continue
            style.tagSymbol(entity, name, [TAG] + ([category] if category else []))
    return failed


# -- Lectura ------------------------------------------------------------------------------------

class Library:
    """La galería ya convertida. Lista y busca con SQL y arma cada símbolo cuando se pide."""

    def __init__(self, path):
        uri = "file:" + os.path.abspath(path).replace("\\", "/").replace("?", "%3f").replace("#", "%23") + "?mode=ro"
        self.connection = sqlite3.connect(uri, uri=True)
        self.folder = os.path.dirname(os.path.abspath(path))
        self.info = dict(self.connection.execute("SELECT key, value FROM sa_info"))

    def categories(self, kind):
        """Categorías que tienen algo de ese tipo, en el orden de ArcGIS Pro."""
        return [row[0] for row in self.connection.execute(
            "SELECT category FROM sa_index WHERE kind = ? GROUP BY category ORDER BY min(position)", (kind,))]

    def entries(self, kind, category=None, text=""):
        """``[(nombre, etiqueta, categoría)]``. Cada palabra de ``text`` debe estar en el nombre o en la categoría."""
        query, values = "SELECT name, label, category FROM sa_index WHERE kind = ?", [kind]
        if category is not None:
            query, values = query + " AND category = ?", values + [category]
        rows = self.connection.execute(query + " ORDER BY position", values).fetchall()
        words = text.casefold().split()
        return [row for row in rows if all(word in f"{row[1]} {row[2]}".casefold() for word in words)]

    def _element(self, table, name):
        from qgis.PyQt.QtXml import QDomDocument

        row = self.connection.execute(f"SELECT xml FROM {table} WHERE name = ?", (name,)).fetchone()  # nosec B608
        document = QDomDocument()
        if row is None or not document.setContent(row[0]):
            return None, None
        return document, document.documentElement()  # el elemento vive mientras viva el documento

    def symbol(self, name):
        from qgis.core import QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol, QgsReadWriteContext, QgsSymbolLayerUtils

        document, element = self._element("symbol", name)
        if document is None:
            return None
        kinds = {"marker": QgsMarkerSymbol, "line": QgsLineSymbol, "fill": QgsFillSymbol}
        if element.attribute("type") not in kinds:
            return None
        loaded = QgsSymbolLayerUtils.loadSymbol(element, QgsReadWriteContext())
        return loaded if isinstance(loaded, kinds[element.attribute("type")]) else None

    def _source(self, name):
        """El CIM guardado de ese símbolo, o ``None`` (la galería de la versión 0.46 no los guardaba)."""
        if self.info.get("format") == "1":
            return None
        row = self.connection.execute("SELECT cim FROM sa_source WHERE name = ?", (name,)).fetchone()
        return json.loads(row[0]) if row else None

    def is_north_arrow(self, name):
        return (self._source(name) or {}).get("type") in north_arrows.TYPES

    def north_arrow(self, name, place):
        """La flecha con declinación armada para ese lugar (:class:`north_arrows.Place`)."""
        data = self._source(name)
        load_fonts(data, self.info.get("source"))
        return cim.convert_symbol(north_arrows.symbol(data, place))

    def _original(self, query, value):
        """Un dato del estilo instalado de ArcGIS Pro, descomprimido."""
        source = self.info.get("source", "")
        if not os.path.isfile(source):
            raise arcgis_3d.Gallery3DError(tr("no está el estilo de ArcGIS Pro ({source}): queda su imagen").format(source=source))
        try:
            connection = sqlite3.connect("file:" + source.replace("\\", "/").replace("?", "%3f").replace("#", "%23") + "?mode=ro", uri=True)
            try:
                row = connection.execute(query, (value,)).fetchone()
            finally:
                connection.close()
        except sqlite3.Error as error:
            raise arcgis_3d.Gallery3DError(tr("no se pudo leer el estilo de ArcGIS Pro: {error}").format(error=error)) from error
        if row is None:
            raise arcgis_3d.Gallery3DError(tr("el estilo de ArcGIS Pro ya no trae ese elemento: actualiza la galería"))
        content = row[0].encode() if isinstance(row[0], str) else bytes(row[0])
        try:
            return zlib.decompress(content)
        except zlib.error:  # se guardó sin comprimir
            return content

    def symbol_3d(self, name):
        """Cómo se ve en 3D ese símbolo: ``{"model": …}`` o ``{"parts": …}`` más ``"notes"``; ``None`` si no es 3D.

        Lanza :class:`arcgis_3d.Gallery3DError` si es 3D y no se puede armar.
        """
        data = self._source(name)
        if not data:
            return None
        if data.get("type") == "building":
            def package():
                symbol = arcgis_import.decode(self._original("SELECT CONTENT FROM DATA WHERE KEY = ?", data["key"]))
                return arcgis_3d.package_content(symbol)

            parts, notes = arcgis_3d.building_parts(data["name"], package, os.path.join(self.folder, "edificios"))
            return {"parts": parts, "notes": notes}
        if arcgis_3d.is_model(data):
            read = lambda key: self._original("SELECT CONTENT FROM BINARIES WHERE MD5 = ?", key)  # noqa: E731
            return {"model": arcgis_3d.model_entry(data, read, os.path.join(self.folder, "modelos")), "notes": []}
        return None

    def ramp(self, name):
        from qgis.core import QgsSymbolLayerUtils

        document, element = self._element("colorramp", name)
        return QgsSymbolLayerUtils.loadColorRamp(element) if document is not None else None

    def outdated(self, source):
        """``True`` si el estilo de ArcGIS Pro o la conversión cambiaron desde que se armó."""
        if self.info.get("format") != str(FORMAT):
            return True
        return bool(source) and self.info.get("modified") != str(int(os.stat(source).st_mtime))

    def close(self):
        self.connection.close()


_open = {}


def library(path=None):
    """La galería de este perfil (se abre una sola vez), o ``None`` si no se ha traído."""
    path = path or library_path()
    if path not in _open:
        if not os.path.isfile(path):
            return None
        _open[path] = Library(path)
    return _open[path]


def close_library():
    """Cierra la galería abierta: en Windows no se puede reemplazar un archivo en uso."""
    while _open:
        _open.popitem()[1].close()
