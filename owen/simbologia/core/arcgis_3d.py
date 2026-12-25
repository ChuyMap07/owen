"""Modelos y edificios 3D de la galería de ArcGIS Pro, listos para el panel de simbología 3D.

Todo sale del estilo instalado en la computadora del usuario y se guarda en su perfil: aquí no hay contenido de Esri,
solo las medidas de los cinco edificios, cuyas reglas (``.rpk``) únicamente las sabe ejecutar ArcGIS.
"""

import base64
import os
import tempfile

from qgis.PyQt.QtCore import QRectF
from qgis.PyQt.QtGui import QColor, QImage, QPainter

from . import cim, gltf_model
from ..i18n import tr

RESTRICTED = tr("ArcGIS Pro marca este modelo como restringido, así que no se copia: queda su imagen, también en la vista 3D")


class Gallery3DError(ValueError):
    """Un elemento 3D de la galería que no se puede usar; el texto es para el usuario."""


def _first_layer(data):
    layers = data.get("symbolLayers") if isinstance(data, dict) else None
    return layers[0] if layers else {}


# -- Modelos ---------------------------------------------------------------------------------

def is_model(data):
    return _first_layer(data).get("type") == "CIMglTFMarker3D" and str(_first_layer(data).get("modelURI", "")).startswith("STYLEPATH=")


def model_id(data):
    return _first_layer(data)["modelURI"].split("=", 1)[1]


def model_source(data):
    """Lo que hace falta guardar del CIM de un modelo: todo menos su imagen, que ya está en el símbolo 2D."""
    return {"type": data["type"], "symbolLayers": [{key: value for key, value in _first_layer(data).items() if key != "thumbnail"}]}


def model_entry(data, read, folder):
    """Modelo listo para QGIS: ``{"model", "scale", "origin"}``. ``read`` da el contenido binario de un identificador."""
    layer = _first_layer(data)
    if layer.get("isRestricted"):
        raise Gallery3DError(RESTRICTED)
    content = read(model_id(data))
    try:
        low, high = gltf_model.bounds(gltf_model.read(content)[0])
        tint = cim.cim_color(layer["tintColor"], []) if layer.get("tintColor") else None
        name = model_id(data) + (f"_{tint.name()[1:]}" if tint else "") + ".obj"
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            gltf_model.write_obj(content, path, tint)
    except (ValueError, KeyError, IndexError, TypeError, OSError) as error:  # un modelo mal formado o sin espacio en disco
        raise Gallery3DError(tr("no se pudo preparar el modelo ({v}): queda su imagen").format(v=error or type(error).__name__)) from error
    native = [b - a for a, b in zip(low, high)]  # ancho, alto y fondo: en un glTF la altura es Y
    wanted = layer.get("width"), layer.get("size"), layer.get("depth")
    ratios = [float(w) / n if w and n > 1e-6 else None for w, n in zip(wanted, native)]
    known = [ratio for ratio in ratios if ratio]
    width, height, depth = [ratio or (known[0] if known else 1.0) for ratio in ratios]
    entry = {"model": path, "scale": [width, height, depth]}
    if layer.get("useAnchorPoint"):
        anchor = layer.get("anchorPoint") or {}
        x, y, z = (float(anchor.get(axis) or 0) for axis in "xyz")
        if layer.get("anchorPointUnits") == "Absolute":
            shift = (x / width, z / height, -y / depth)
        else:  # fracción de la caja del modelo
            shift = (x * native[0], z * native[1], -y * native[2])
        entry["origin"] = [(a + b) / 2 + s for a, b, s in zip(low, high, shift)]
    return entry


# -- Edificios ---------------------------------------------------------------------------------

#: Medidas de ArcGIS Pro 3.4 (exportando un polígono de prueba con cada símbolo). ``fill`` y ``line`` son la huella en el mapa 2D.
BUILDINGS = {
    "Stacked Vertical Blocks": {
        "fill": "#cccccc", "line": "#808284",
        "parts": [
            {"base": 0, "height": 20, "color": "#808284", "faces": "walls"},
            {"base": 20, "height": 20, "color": "#cccccc", "faces": "walls"},
            {"base": 0, "height": 40, "color": "#333333", "faces": "roof"},
        ],
    },
    "Extruded Building Shape": {
        "fill": "#b9a79c", "line": "#808080",
        "parts": [
            {"base": 0, "height": 20, "color": "#b08a7a", "faces": "walls", "image": "wall", "texture_size": 5, "edges": True, "edge_color": "#e5e5e5",
             "edge_width": 1},
            {"base": 0, "height": 20, "color": "#77787a", "faces": "roof", "image": "roof", "texture_size": 5},
        ],
        "images": {"wall": (5, 5, [("assets/Facades/Brick.jpg", 0, 5, 5)]), "roof": (5, 5, [("assets/Roofs/Shingle.png", 0, 5, 5)])},
    },
    "International Building": {
        "fill": "#c8c8c8", "line": "#808080",
        "parts": [
            {"base": 0, "height": 15, "color": "#9a9a98", "faces": "walls", "image": "wall", "texture_size": 15},
            {"base": 0, "height": 15, "color": "#8c8c8a", "faces": "roof"},
        ],
        "images": {"wall": (15, 15, [("assets/Facades/International/Groundfloors/g_f001_t004_Residential_000.jpg", 0, 5, 15),
                                      ("assets/Facades/International/Upperfloors/u_f003_t004_Residential_000.jpg", 5, 10, 15)])},
        "notes": [tr("ArcGIS sortea la fachada y el techo de cada edificio y remata con un piso retranqueado; aquí todos llevan la misma fachada y techo liso")],
    },
    "Parcel Cage": {"line": "#ffff00", "cage": (5, 10)},
    "Region Cage": {"line": "#ffff00", "cage": (5, 500)},
}
SIDE = 768  # píxeles; nunca 256: QGIS deja negras las texturas que miden justo 256 × 256


def building(data):
    """Nombre de las reglas de un edificio conocido, o ``""``."""
    name = str(_first_layer(data).get("rulePackageName", "")) if _first_layer(data).get("type") == "CIMProceduralSymbolLayer" else ""
    return name if name in BUILDINGS and data.get("type") == "CIMPolygonSymbol" else ""


def footprint(name):
    """Símbolo de polígono (CIM) para el mapa 2D, donde ArcGIS solo dibuja las reglas en 3D."""
    recipe = BUILDINGS[name]

    def color(text):
        value = QColor(text)
        return {"type": "CIMRGBColor", "values": [value.red(), value.green(), value.blue(), 100]}

    layers = [{"type": "CIMSolidStroke", "enable": True, "width": 1, "color": color(recipe["line"])}]
    if "fill" in recipe:
        layers.append({"type": "CIMSolidFill", "enable": True, "color": color(recipe["fill"])})
    return {"type": "CIMPolygonSymbol", "symbolLayers": layers}


def building_parts(name, package, folder):
    """``(pisos, avisos)`` para la extrusión por partes. ``package`` da el contenido del ``.rpk`` cuando hacen falta sus imágenes."""
    recipe = BUILDINGS[name]
    if "cage" in recipe:
        floors, height = recipe["cage"]
        return [{"base": floor * height, "height": height, "opacity": 0.0, "edges": True, "edge_color": recipe["line"], "edge_width": 3}
                for floor in range(floors)], [tr("las barras de la jaula son líneas de 3 píxeles, no barras con grosor en metros")]
    notes, images = list(recipe.get("notes", [])), {}
    if recipe.get("images"):
        try:
            images = _textures(name, recipe["images"], package, folder)
            notes.append(tr("las imágenes se alinean con el mapa y con la altitud 0, no con cada esquina del edificio"))
        except (ValueError, OSError, RuntimeError) as error:
            notes.append(tr("sin las imágenes de los muros, van colores lisos ({error})").format(error=error))
    parts = []
    for source in recipe["parts"]:
        part = {key: value for key, value in source.items() if key not in ("image", "texture_size")}
        if source.get("image") in images:
            part.update(material="texture", texture=images[source["image"]], texture_size=source["texture_size"])
        parts.append(part)
    return parts, notes


def _textures(name, wanted, package, folder):
    """Arma las imágenes de muros y techos con las del paquete de reglas. ``{clave: ruta}``."""
    slug = name.lower().replace(" ", "_")
    paths = {key: os.path.join(folder, f"{slug}_{key}.png") for key in wanted}
    if all(os.path.isfile(path) for path in paths.values()):
        return paths
    files = read_package(package(), [piece[0] for _, _, pieces in wanted.values() for piece in pieces])
    os.makedirs(folder, exist_ok=True)
    for key, (width, height, pieces) in wanted.items():
        canvas = QImage(SIDE, SIDE, QImage.Format.Format_RGB32)
        canvas.fill(QColor("white"))
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for file_name, bottom, tall, wide in pieces:
            picture = QImage()
            if not picture.loadFromData(files[file_name]):
                painter.end()
                raise ValueError(tr("no se pudo leer {file_name}").format(file_name=file_name))
            painter.drawImage(QRectF(0, SIDE * (height - bottom - tall) / height, SIDE * wide / width, SIDE * tall / height), picture)
        painter.end()
        canvas = canvas.transformed(_upside_down())  # QGIS dibuja las texturas de los muros de cabeza
        if not canvas.save(paths[key]):
            raise OSError(tr("no se pudo guardar {v}").format(v=paths[key]))
    return paths


def _upside_down():
    from qgis.PyQt.QtGui import QTransform

    return QTransform.fromScale(1, -1)


def package_content(data):
    """El ``.rpk`` que lleva dentro un símbolo por reglas."""
    return base64.b64decode(_first_layer(data)["rulePackage"].split("base64,", 1)[1])


def read_package(content, names):
    """``{nombre: contenido}`` de esos archivos de un ``.rpk``, que es un archivo 7z."""
    from osgeo import gdal

    if "/vsi7z/" not in gdal.GetFileSystemsPrefixes():
        raise ValueError(tr("este QGIS no sabe abrir archivos 7z"))
    handle, path = tempfile.mkstemp(suffix=".7z")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(content)
        result = {}
        for name in names:
            inside = f"/vsi7z/{{{path}}}/{name}"
            info = gdal.VSIStatL(inside)
            if info is None:
                raise ValueError(tr("el paquete de reglas no trae {name}").format(name=name))
            opened = gdal.VSIFOpenL(inside, "rb")
            try:
                result[name] = bytes(gdal.VSIFReadL(1, info.size, opened))
            finally:
                gdal.VSIFCloseL(opened)
        return result
    finally:
        os.remove(path)
