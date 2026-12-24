"""Modelos glTF binarios (``.glb``): medidas y conversión a OBJ.

QGIS no dibuja los materiales de los ``.glb`` (los carga, pero quedan invisibles); los de un OBJ, sí. Tampoco dibuja
las partes transparentes de una imagen, así que las hojas de los árboles se recortan aquí en la geometría.
"""

import json
import os
import struct
from array import array

from qgis.PyQt.QtGui import QColor, QImage, QPainter
from ..i18n import tr

_SIZES = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
_TYPES = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
_NORMALIZED = {5120: 127.0, 5121: 255.0, 5122: 32767.0, 5123: 65535.0}


class ModelError(ValueError):
    """El modelo no se puede leer."""


def read(data):
    """``(json, bloque binario)`` de un ``.glb``."""
    if data[:4] != b"glTF":
        raise ModelError(tr("el modelo no es un glTF binario"))
    position, document, binary = 12, None, b""
    while position + 8 <= len(data):
        size, kind = struct.unpack_from("<II", data, position)
        chunk = data[position + 8:position + 8 + size]
        if kind == 0x4E4F534A:
            document = json.loads(chunk)
        elif kind == 0x004E4942:
            binary = chunk
        position += 8 + size
    if document is None:
        raise ModelError(tr("el modelo no tiene descripción"))
    required = set(document.get("extensionsRequired") or []) - {"KHR_texture_transform", "KHR_materials_unlit"}
    if required:
        raise ModelError(tr("el modelo usa extensiones de glTF no admitidas: ") + ", ".join(sorted(required)))
    return document, binary


def _view(document, binary, index):
    view = document["bufferViews"][index]
    start = view.get("byteOffset", 0)
    return binary[start:start + view["byteLength"]], view.get("byteStride")


def accessor(document, binary, index):
    """Filas (tuplas) de un accesor."""
    info = document["accessors"][index]
    count, width, code = info["count"], _SIZES[info["type"]], _TYPES[info["componentType"]]
    item = struct.calcsize(code) * width
    if "bufferView" not in info:
        return [(0,) * width] * count
    data, stride = _view(document, binary, info["bufferView"])
    offset, stride = info.get("byteOffset", 0), stride or item
    if stride == item:
        values = array(code)
        values.frombytes(data[offset:offset + item * count])
        rows = list(zip(*[iter(values)] * width))
    else:
        rows = [struct.unpack_from(f"<{width}{code}", data, offset + stride * i) for i in range(count)]
    if info.get("normalized") and info["componentType"] in _NORMALIZED:
        top = _NORMALIZED[info["componentType"]]
        rows = [tuple(value / top for value in row) for row in rows]
    return rows


def _matrix(node):
    """Transformación de un nodo, por filas."""
    if "matrix" in node:
        m = node["matrix"]
        return [[m[column * 4 + row] for column in range(4)] for row in range(3)]
    (x, y, z, w), move, scale = node.get("rotation", (0, 0, 0, 1)), node.get("translation", (0, 0, 0)), node.get("scale", (1, 1, 1))
    turn = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return [[turn[row][column] * scale[column] for column in range(3)] + [move[row]] for row in range(3)]


def _product(a, b):
    return [[sum(a[row][k] * b[k][column] for k in range(3)) + (a[row][3] if column == 3 else 0) for column in range(4)] for row in range(3)]


def meshes(document):
    """``(transformación, primitiva)`` de lo que se ve en la escena. Las copias simplificadas (``MSFT_lod``) no están en ella."""
    scenes = document.get("scenes") or [{"nodes": range(len(document.get("nodes") or []))}]
    pending = [([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]], index) for index in reversed(list(scenes[document.get("scene", 0)].get("nodes") or []))]
    while pending:
        parent, index = pending.pop()
        node = document["nodes"][index]
        matrix = _product(parent, _matrix(node))
        if "mesh" in node:
            for primitive in document["meshes"][node["mesh"]]["primitives"]:
                yield matrix, primitive
        pending += [(matrix, child) for child in reversed(node.get("children") or [])]


def _apply(m, p):
    return tuple(m[row][0] * p[0] + m[row][1] * p[1] + m[row][2] * p[2] + m[row][3] for row in range(3))


def bounds(document):
    """``(mínimos, máximos)`` del modelo en su propio sistema (Y hacia arriba), con los límites que declara el archivo."""
    low, high = [float("inf")] * 3, [float("-inf")] * 3
    for matrix, primitive in meshes(document):
        info = document["accessors"][primitive["attributes"]["POSITION"]]
        ends = info["min"], info["max"]
        for corner in range(8):
            point = _apply(matrix, [ends[corner >> axis & 1][axis] for axis in range(3)])
            low, high = [min(a, b) for a, b in zip(low, point)], [max(a, b) for a, b in zip(high, point)]
    if low[0] == float("inf"):
        raise ModelError(tr("el modelo no tiene caras"))
    return low, high


def _triangles(mode, indexes):
    if mode == 4:
        return zip(*[iter(indexes)] * 3)
    if mode == 5:
        return [(indexes[i], indexes[i + 1 + i % 2], indexes[i + 2 - i % 2]) for i in range(len(indexes) - 2)]
    if mode == 6:
        return [(indexes[0], indexes[i], indexes[i + 1]) for i in range(1, len(indexes) - 1)]
    return []  # puntos y líneas


class _Alpha:
    """Transparencia de una imagen, reducida, para recortar los triángulos."""

    SIDE = 128

    def __init__(self, picture, limit):
        small = picture.scaled(self.SIDE, self.SIDE).convertToFormat(QImage.Format.Format_ARGB32)
        data = small.constBits()
        data.setsize(small.sizeInBytes())
        self.alpha, self.limit = bytes(data)[3::4], limit * 255

    def solid(self, u, v):
        side = self.SIDE
        return self.alpha[int(v % 1 * side) % side * side + int(u % 1 * side) % side] >= self.limit


_PROBES = [(a / 6, b / 6) for a in range(7) for b in range(7 - a)]


def _middle(a, b):
    return tuple((x + y) / 2 for x, y in zip(a, b))


def _cut(corners, alpha, depth):
    """Los pedazos de un triángulo donde la imagen no es transparente. Cada esquina es ``(x, y, z, u, v, normal…)``."""
    a, b, c = corners
    seen = {alpha.solid(a[3] + (b[3] - a[3]) * s + (c[3] - a[3]) * t, a[4] + (b[4] - a[4]) * s + (c[4] - a[4]) * t) for s, t in _PROBES}
    if seen == {True}:
        return [corners]
    if seen == {False}:
        return []
    if not depth:
        return [corners] if alpha.solid((a[3] + b[3] + c[3]) / 3, (a[4] + b[4] + c[4]) / 3) else []
    ab, bc, ca = _middle(a, b), _middle(b, c), _middle(c, a)
    return [piece for part in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)) for piece in _cut(part, alpha, depth - 1)]


def _hex(color):
    return QColor(*[max(0, min(255, round(float(c) * 255))) for c in color[:3]])


def _picture(document, binary, texture, color):
    """Imagen de una textura, multiplicada por el color del material."""
    source = document["textures"][texture["index"]].get("source")
    info = document["images"][source] if source is not None else {}
    picture = QImage()
    if "bufferView" in info:
        picture.loadFromData(bytes(_view(document, binary, info["bufferView"])[0]))
    if picture.isNull():
        raise ModelError(tr("no se pudo leer una imagen del modelo"))
    picture = picture.convertToFormat(QImage.Format.Format_ARGB32)
    if color != QColor(255, 255, 255):
        alpha = picture.copy()
        painter = QPainter(picture)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
        painter.fillRect(picture.rect(), color)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        painter.drawImage(0, 0, alpha)
        painter.end()
    return picture


def _average(picture):
    """Color medio de lo que se ve de la imagen."""
    pixel = picture.scaled(32, 32)
    seen = [pixel.pixelColor(x, y) for x in range(32) for y in range(32)]
    seen = [c for c in seen if c.alpha() > 127] or seen
    return [sum(getattr(c, part)() for c in seen) / len(seen) for part in ("redF", "greenF", "blueF")]


def write_obj(data, path, tint=None):
    """Escribe ``path`` (``.obj``) con sus materiales e imágenes al lado. ``tint`` es el color de matiz del símbolo."""
    document, binary = read(data)
    base, folder = os.path.splitext(os.path.basename(path))[0], os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    lines, materials, used = [f"mtllib {base}.mtl"], [], {}
    count = 1

    def material(index):
        """``(nombre, dato de la textura, transparencia)``; la primera vez lo escribe."""
        if index in used:
            return used[index]
        info = document["materials"][index] if index >= 0 else {}
        rough = info.get("pbrMetallicRoughness") or {}
        # En los modelos de ArcGIS Pro el color del material ya está en sRGB (medido contra sus miniaturas).
        color = _hex(rough.get("baseColorFactor", (1, 1, 1)))
        if tint is not None:
            if (info.get("extras") or {}).get("ESRI_externalColorMixMode") == "replace":
                color = QColor(tint)
            else:
                color = QColor(*[round(a * b / 255) for a, b in zip(color.getRgb()[:3], QColor(tint).getRgb()[:3])])
        name, texture, alpha = f"m{len(used)}", rough.get("baseColorTexture"), None
        shown, file_name = (color.redF(), color.greenF(), color.blueF()), ""
        if texture:
            picture = _picture(document, binary, texture, color)
            shown, file_name = _average(picture), f"{base}_{len(used)}.png"
            if info.get("alphaMode", "OPAQUE") != "OPAQUE" and picture.hasAlphaChannel():
                alpha = _Alpha(picture, info.get("alphaCutoff", 0.5) if info["alphaMode"] == "MASK" else 0.1)
            if not picture.convertToFormat(QImage.Format.Format_RGB32).save(os.path.join(folder, file_name)):
                raise ModelError(tr("no se pudo guardar {file_name}").format(file_name=file_name))
        materials.extend([f"newmtl {name}", "Ka {:.4f} {:.4f} {:.4f}".format(*[c * 0.4 for c in shown]),
                          "Kd {:.4f} {:.4f} {:.4f}".format(color.redF(), color.greenF(), color.blueF()), "Ks 0 0 0", "Ns 1", "d 1"])
        if file_name:
            materials.append(f"map_Kd {file_name}")
        used[index] = name, texture, alpha
        return used[index]

    for matrix, primitive in meshes(document):
        attributes = primitive["attributes"]
        name, texture, alpha = material(primitive.get("material", -1))
        points = [_apply(matrix, p) for p in accessor(document, binary, attributes["POSITION"])]
        shift = ((texture or {}).get("extensions") or {}).get("KHR_texture_transform") or {}
        channel = f"TEXCOORD_{shift.get('texCoord', (texture or {}).get('texCoord', 0))}"
        if channel in attributes:
            (sx, sy), (ox, oy) = shift.get("scale", (1, 1)), shift.get("offset", (0, 0))
            places = [(u * sx + ox, v * sy + oy) for u, v in accessor(document, binary, attributes[channel])]
        else:
            places, alpha = [(0, 0)] * len(points), None
        normals = [()] * len(points)
        if "NORMAL" in attributes:
            still = [row[:3] + [0] for row in matrix]
            normals = [_unit(_apply(still, n[:3])) for n in accessor(document, binary, attributes["NORMAL"])]
        corners = [(*p, *t, *n) for p, t, n in zip(points, places, normals)]
        indexes = [row[0] for row in accessor(document, binary, primitive["indices"])] if "indices" in primitive else range(len(points))
        triangles = list(_triangles(primitive.get("mode", 4), indexes))
        if alpha:
            # Cuantos menos triángulos, más fino el recorte: así ningún modelo se vuelve demasiado pesado.
            depth = next((depth for depth, most in ((4, 400), (3, 2500), (2, 10000), (1, 40000)) if len(triangles) <= most), 0)
            pieces = [piece for t in triangles for piece in _cut(tuple(corners[i] for i in t), alpha, depth)]
            order, triangles = {}, []
            for piece in pieces:
                triangles.append([order.setdefault(corner, len(order)) for corner in piece])
            corners = list(order)
        if not triangles:
            continue
        lines.append(f"usemtl {name}")
        lines += ["v {:.5g} {:.5g} {:.5g}".format(*c) for c in corners]
        lines += [f"vt {c[3]:.5g} {1 - c[4]:.5g}" for c in corners]
        shaded = len(corners[0]) > 5
        if shaded:
            lines += ["vn {:.4g} {:.4g} {:.4g}".format(*c[5:]) for c in corners]
        else:  # las normales se numeran igual que los vértices
            lines += ["vn 0 1 0"] * len(corners)
        lines += ["f " + " ".join(f"{count + i}/{count + i}/{count + i}" if shaded else f"{count + i}/{count + i}" for i in t) for t in triangles]
        count += len(corners)
    with open(os.path.join(folder, base + ".mtl"), "w", encoding="utf-8") as file:
        file.write("\n".join(materials) + "\n")
    with open(path + ".tmp", "w", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")
    os.replace(path + ".tmp", path)  # el .obj aparece al final y completo
    return path


def _unit(n):
    size = sum(c * c for c in n) ** 0.5 or 1
    return tuple(c / size for c in n)
